"""Finding my recurring opening mistakes.

A "leak" is a move I play repeatedly in a position I reach often, and that the engine
rates clearly below its best move. Leaks are ranked by how much they cost overall:
number of games times the drop in expected score.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from django.conf import settings

from games import openings
from games.chess_utils import board_from_key, win_percent
from games.tree import GameFilters, Graph, load_graph
from jobs import services as jobs
from repertoire.services import Choice, reached_keys, repertoires

from .engine import EngineService, engine_service, evaluate
from .models import PositionEval

# Drop in expected score (points out of 100), the scale Lichess uses.
INACCURACY, MISTAKE, BLUNDER = 5.0, 10.0, 15.0


def severity(loss: float) -> str:
    if loss >= BLUNDER:
        return "gaffe"
    if loss >= MISTAKE:
        return "erreur"
    return "imprécision"


@dataclass(frozen=True)
class Target:
    key: str
    weight: int  # games reaching the position


def analysis_targets(graph: Graph, min_games: int = 2, max_ply: int | None = None) -> list[Target]:
    """Positions worth evaluating for one colour, most visited first.

    For each position where I am to move and that I reached at least `min_games` times:
    the position itself (what is best there?) and the positions after each move I
    repeated (what did my move cost?).
    """
    max_ply = settings.MAX_ANALYSED_PLIES if max_ply is None else max_ply
    paths = graph.paths()
    weights: dict[str, int] = {}
    for key, path in paths.items():
        if len(path) >= max_ply or not graph.is_my_turn(key):
            continue
        total = graph.games_at(key)
        if total < min_games:
            continue
        weights[key] = max(weights.get(key, 0), total)
        for edge in graph.moves(key):
            if edge.games >= min_games:
                weights[edge.key_after] = max(weights.get(edge.key_after, 0), edge.games)
    targets = [Target(key, weight) for key, weight in weights.items()]
    targets.sort(key=lambda t: -t.weight)
    return targets


def all_targets(min_games: int = 2) -> list[Target]:
    merged: dict[str, int] = {}
    for color in ("white", "black"):
        graph = load_graph(GameFilters(color=color))
        for target in analysis_targets(graph, min_games):
            merged[target.key] = max(merged.get(target.key, 0), target.weight)
    return sorted((Target(k, w) for k, w in merged.items()), key=lambda t: -t.weight)


def pending_targets(min_games: int = 2, depth: int | None = None) -> tuple[list[Target], int]:
    """Targets not evaluated deeply enough yet, and the total number of targets."""
    depth = depth or settings.ANALYSIS_DEPTH
    targets = all_targets(min_games)
    known = set(PositionEval.objects.filter(depth__gte=depth).values_list("key", flat=True))
    return [t for t in targets if t.key not in known], len(targets)


def run_analysis(
    state: jobs.JobState,
    min_games: int = 2,
    depth: int | None = None,
    engine: EngineService | None = None,
) -> int:
    """Evaluate every pending target. Returns the number of positions analysed."""
    engine = engine or engine_service
    pending, total = pending_targets(min_games, depth)
    state.total = total
    state.done = total - len(pending)
    analysed = 0
    for target in pending:
        if state.stop_requested:
            break
        evaluate(board_from_key(target.key), depth, engine)
        analysed += 1
        state.done += 1
        state.message = f"{state.done} / {total} positions"
    state.result["analysed"] = analysed
    return analysed


def start_analysis(min_games: int = 2) -> tuple[dict, bool]:
    return jobs.start("analysis", lambda state: run_analysis(state, min_games))


def load_evals() -> dict[str, PositionEval]:
    return {row.key: row for row in PositionEval.objects.all()}


def move_loss(before: PositionEval | None, after: PositionEval | None) -> dict | None:
    """What a move cost, given the evaluations before and after it.

    `before` is from my point of view (I am to move), `after` from the opponent's (they
    are to move), hence the sign flip.
    """
    if before is None or after is None:
        return None
    win_before = win_percent(before.cp, before.mate)
    after_cp = -after.cp if after.cp is not None else None
    after_mate = -after.mate if after.mate is not None else None
    if after.mate == 0:  # my move delivered mate
        after_mate, after_cp = 1, None
    win_after = win_percent(after_cp, after_mate)
    loss_cp = None
    if before.cp is not None and after_cp is not None:
        loss_cp = max(0, before.cp - after_cp)
    return {
        "loss": round(max(0.0, win_before - win_after), 1),
        "loss_cp": loss_cp,
        "eval_before": {"cp": before.cp, "mate": before.mate},
        "eval_after": {"cp": after_cp, "mate": after_mate},
    }


def leak_status(choices: list[Choice], move_uci: str, last_played) -> tuple[str, Choice | None]:
    """Where I stand on a leak, given my moves there in each repertoire of the colour.

    - "open": no repertoire plays another move, or one still plays the leaking move;
    - "fixed": the repertoires that have a move here play another one;
    - "relapse": fixed, but a game played since the first correction still has it.
    Returns the status and the correction (the first repertoire's other move).
    """
    if any(c.uci == move_uci for c in choices):
        return "open", None
    if not choices:
        return "open", None
    correction = choices[0]
    first_fix = min(c.chosen_at for c in choices)
    if last_played is not None and last_played > first_fix:
        return "relapse", correction
    return "fixed", correction


# Relapses first, then the open leaks, then the fixed ones; the most costly first in each.
STATUS_ORDER = {"relapse": 0, "open": 1, "fixed": 2}


def find_leaks(
    filters: GameFilters,
    min_games: int = 2,
    min_loss: float = INACCURACY,
    repertoire: Mapping[str, list[Choice]] | None = None,
) -> list[dict]:
    """My repeated moves that lose at least `min_loss` points of expected score.

    `repertoire`: my moves by position, one per repertoire (choices_by_key). Each leak
    names the repertoire its correction belongs in (`target_repertoire_id`): the first one
    whose lines lead to the position, if any.
    """
    graph = load_graph(filters)
    evals = load_evals()
    repertoire = repertoire or {}
    reaching = [(rep.id, reached_keys(rep)) for rep in repertoires(filters.color)]
    leaks: list[dict] = []
    for key, path in graph.paths().items():
        if not graph.is_my_turn(key):
            continue
        before = evals.get(key)
        if before is None or not before.best_uci:
            continue
        moves = graph.moves(key)
        total = sum(e.games for e in moves)
        choices = repertoire.get(key, [])
        target = next((rid for rid, keys in reaching if key in keys), None)
        for edge in moves:
            if edge.games < min_games or edge.uci == before.best_uci:
                continue
            cost = move_loss(before, evals.get(edge.key_after))
            if cost is None or cost["loss"] < min_loss:
                continue
            opening = openings.classify_line(path)
            status, choice = leak_status(choices, edge.uci, edge.last_played)
            still = [c for c in choices if c.uci == edge.uci]
            leaks.append(
                {
                    "key": key,
                    "line": path,
                    "position_games": total,
                    "move": edge.as_dict(),
                    "best_san": before.best_san,
                    "best_uci": before.best_uci,
                    "pv_san": before.pv_san or None,
                    "severity": severity(cost["loss"]),
                    "weight": round(edge.games * cost["loss"], 1),
                    "status": status,
                    # The correction, or the leaking move itself when a repertoire holds it.
                    "repertoire_move": choice.san if choice else (still[0].san if still else None),
                    "repertoire_level": choice.srs_level if choice else None,
                    "fixed_at": (min(c.chosen_at for c in choices).isoformat() if choice else None),
                    "fixed_in": choice.repertoire_name if choice else None,
                    "still_in": [c.repertoire_name for c in still],
                    "target_repertoire_id": target,
                    "opening": opening.name if opening else None,
                    **cost,
                }
            )
    leaks.sort(key=lambda leak: (STATUS_ORDER[leak["status"]], -leak["weight"]))
    return leaks
