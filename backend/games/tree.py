"""The tree of my games: what I play, how often, and how it goes.

Everything here reads `GamePly`, where each opening ply of each game is keyed by the
position it was played from. Grouping by that key merges all games into one tree in
which transpositions meet.
"""

from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time

from django.db.models import Count, F, Max, Min, Q

from . import openings
from .chess_utils import START_KEY, turn_of_key
from .models import Game, GamePly

TIME_CLASSES = ("bullet", "blitz", "rapid", "classical", "daily")
NEWEST_FIRST = F("played_at").desc(nulls_last=True)


@dataclass(frozen=True)
class GameFilters:
    """Which of my games are taken into account."""

    color: str  # "white" | "black": the side I played
    time_classes: tuple[str, ...] = ()
    since: date | None = None
    until: date | None = None
    min_opponent_elo: int | None = None
    max_opponent_elo: int | None = None
    platform: str | None = None

    def q(self, prefix: str = "") -> Q:
        """Condition on `Game`; `prefix="game__"` to apply it from `GamePly`."""
        conds = {"my_color": self.color}
        if self.time_classes:
            conds["time_class__in"] = self.time_classes
        if self.since:
            conds["played_at__gte"] = datetime.combine(self.since, time.min, tzinfo=UTC)
        if self.until:
            conds["played_at__lte"] = datetime.combine(self.until, time.max, tzinfo=UTC)
        if self.min_opponent_elo is not None:
            conds["opponent_elo__gte"] = self.min_opponent_elo
        if self.max_opponent_elo is not None:
            conds["opponent_elo__lte"] = self.max_opponent_elo
        if self.platform:
            conds["platform"] = self.platform
        return Q(**{f"{prefix}{name}": value for name, value in conds.items()})


@dataclass
class Edge:
    """A move played from a position, aggregated over my games."""

    key_before: str
    key_after: str
    san: str
    uci: str
    games: int
    wins: int
    draws: int
    losses: int
    last_played: datetime | None = None

    @property
    def score(self) -> float:
        """My score with this move, in percent."""
        return score(self.wins, self.draws, self.losses)

    def as_dict(self) -> dict:
        return {
            "san": self.san,
            "uci": self.uci,
            "key_after": self.key_after,
            "games": self.games,
            "wins": self.wins,
            "draws": self.draws,
            "losses": self.losses,
            "score": round(self.score, 1),
            "last_played": self.last_played.isoformat() if self.last_played else None,
        }


def score(wins: int, draws: int, losses: int) -> float:
    decided = wins + draws + losses
    return 100 * (wins + 0.5 * draws) / decided if decided else 0.0


def _results(prefix: str = "") -> dict:
    """Aggregates counting my wins, draws and losses among the grouped rows."""
    return {
        name: Count("pk", filter=Q(**{f"{prefix}my_result": result}))
        for name, result in (("wins", "win"), ("draws", "draw"), ("losses", "loss"))
    }


def _edges(filters: GameFilters, key: str | None = None) -> list[Edge]:
    plies = GamePly.objects.filter(filters.q("game__"))
    if key is not None:
        plies = plies.filter(key_before=key)
    rows = (
        plies.order_by()
        .values("key_before", "uci", "key_after")
        .annotate(
            first_san=Min("san"),
            games=Count("game_id", distinct=True),
            last_played=Max("game__played_at"),
            **_results("game__"),
        )
    )
    return [
        Edge(
            key_before=row["key_before"],
            key_after=row["key_after"],
            san=row["first_san"],
            uci=row["uci"],
            games=row["games"],
            wins=row["wins"],
            draws=row["draws"],
            losses=row["losses"],
            last_played=row["last_played"],
        )
        for row in rows
    ]


def _most_played_first(edge: Edge) -> tuple:
    return (-edge.games, edge.san)


def moves_from(key: str, filters: GameFilters) -> list[Edge]:
    """Moves played from one position, most frequent first."""
    return sorted(_edges(filters, key), key=_most_played_first)


@dataclass
class Graph:
    """The whole aggregated tree of my games for one colour."""

    color: str
    edges: dict[str, list[Edge]] = field(default_factory=dict)
    # Shortest known path from the start to each position, as SAN moves.
    _paths: dict[str, list[str]] | None = None

    def moves(self, key: str) -> list[Edge]:
        return self.edges.get(key, [])

    def games_at(self, key: str) -> int:
        return sum(e.games for e in self.moves(key))

    def paths(self) -> dict[str, list[str]]:
        """Breadth-first search from the start position."""
        if self._paths is None:
            paths: dict[str, list[str]] = {START_KEY: []}
            queue = deque([START_KEY])
            while queue:
                key = queue.popleft()
                for edge in self.moves(key):
                    if edge.key_after not in paths:
                        paths[edge.key_after] = paths[key] + [edge.san]
                        queue.append(edge.key_after)
            self._paths = paths
        return self._paths

    def line_to(self, key: str) -> list[str] | None:
        return self.paths().get(key)

    def is_my_turn(self, key: str) -> bool:
        return turn_of_key(key) == self.color


def load_graph(filters: GameFilters) -> Graph:
    """Aggregate every indexed ply of my games in one query."""
    graph = Graph(color=filters.color)
    for edge in _edges(filters):
        graph.edges.setdefault(edge.key_before, []).append(edge)
    for edges in graph.edges.values():
        edges.sort(key=_most_played_first)
    return graph


def games_through(key: str, filters: GameFilters, limit: int = 10) -> list[dict]:
    """Most recent games of mine that reached a position."""
    games = Game.objects.filter(filters.q())
    if key != START_KEY:
        games = games.filter(plies__key_after=key).distinct()
    return [game_summary(g) for g in games.order_by(NEWEST_FIRST, "-id")[:limit]]


def game_summary(game: Game) -> dict:
    return {
        "id": game.id,
        "platform": game.platform,
        "url": game.url or None,
        "white": game.white,
        "black": game.black,
        "white_elo": game.white_elo,
        "black_elo": game.black_elo,
        "opponent": game.opponent or None,
        "opponent_elo": game.opponent_elo,
        "my_color": game.my_color or None,
        "my_result": game.my_result or None,
        "result": game.result,
        "time_class": game.time_class or None,
        "played_at": game.played_at.isoformat() if game.played_at else None,
        "eco": game.eco or None,
        "opening_name": game.opening_name or None,
        "ply_count": game.ply_count,
    }


def openings_summary(filters: GameFilters) -> list[dict]:
    """My results opening by opening, grouped by family.

    "Sicilian Defense: Najdorf Variation" and "Sicilian Defense: Alapin Variation" are
    two variations of the family "Sicilian Defense".
    """
    rows = (
        Game.objects.filter(filters.q())
        .order_by()
        .values("opening_name")
        .annotate(
            first_eco=Min("eco"), games=Count("pk"), last_played=Max("played_at"), **_results()
        )
    )

    families: dict[str, dict] = {}
    for row in rows:
        label = row["opening_name"] or "Sans nom"
        family_name = label.split(":")[0].strip()
        family = families.setdefault(
            family_name,
            {
                "family": family_name,
                "games": 0,
                "wins": 0,
                "draws": 0,
                "losses": 0,
                "variations": [],
            },
        )
        for name in ("games", "wins", "draws", "losses"):
            family[name] += row[name]
        family["variations"].append(
            {
                "name": label,
                "eco": row["first_eco"] or None,
                "line": openings.line_of(label),
                "games": row["games"],
                "wins": row["wins"],
                "draws": row["draws"],
                "losses": row["losses"],
                "score": round(score(row["wins"], row["draws"], row["losses"]), 1),
                "last_played": row["last_played"].isoformat() if row["last_played"] else None,
            }
        )
    out = []
    for family in families.values():
        family["score"] = round(score(family["wins"], family["draws"], family["losses"]), 1)
        family["variations"].sort(key=lambda v: -v["games"])
        # A family opens on its shortest line, i.e. its root position.
        with_line = [v for v in family["variations"] if v["line"]]
        family["line"] = min((v["line"] for v in with_line), key=len, default="")
        out.append(family)
    out.sort(key=lambda f: -f["games"])
    return out


def totals() -> dict:
    """Counts of imported games, for the home page."""
    rows = Game.objects.order_by().values("platform", "my_color").annotate(n=Count("pk"))
    by_platform: dict[str, int] = {}
    by_color = {"white": 0, "black": 0, "unknown": 0}
    for row in rows:
        by_platform[row["platform"]] = by_platform.get(row["platform"], 0) + row["n"]
        by_color[row["my_color"] or "unknown"] += row["n"]
    last = Game.objects.aggregate(last=Max("played_at"))["last"]
    return {
        "games": sum(by_platform.values()),
        "by_platform": by_platform,
        "by_color": by_color,
        "last_played": last.isoformat() if last else None,
    }
