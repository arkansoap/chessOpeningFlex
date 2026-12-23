"""Native Stockfish, driven over UCI, with a cache of evaluations.

The engine process is started on first use and shared by the threads of the web process;
a lock serialises the searches. When no binary is available the service reports itself
unavailable and callers degrade gracefully (the browser keeps its own WASM engine).
"""

import atexit
import logging
import os
import shutil
import threading
from pathlib import Path

import chess
import chess.engine
from django.conf import settings

from games.chess_utils import position_key

from .models import PositionEval

logger = logging.getLogger(__name__)


class EngineUnavailable(RuntimeError):
    """Raised when no Stockfish binary can be started."""


def stockfish_path() -> str | None:
    """Path of a usable engine binary, or None when there is none."""
    configured = settings.STOCKFISH_PATH
    if configured:
        found = shutil.which(configured)
        return found or (configured if Path(configured).exists() else None)
    bundled = settings.BASE_DIR / ".tools" / "stockfish" / "stockfish"
    if bundled.exists():
        return str(bundled)
    return shutil.which("stockfish")


class EngineService:
    def __init__(self, threads: int | None = None, hash_mb: int | None = None) -> None:
        """`threads`, `hash_mb`: the settings of the batch analysis when not given."""
        self._engine: chess.engine.SimpleEngine | None = None
        self._lock = threading.Lock()
        self._threads = threads
        self._hash_mb = hash_mb

    @property
    def available(self) -> bool:
        return stockfish_path() is not None

    def _ensure(self) -> chess.engine.SimpleEngine:
        if self._engine is None:
            path = stockfish_path()
            if path is None:
                raise EngineUnavailable("Stockfish introuvable sur le serveur")
            try:
                engine = chess.engine.SimpleEngine.popen_uci(path)
                # Never more threads than cores: on a small server that would only slow
                # the search down.
                wanted = self._threads or settings.ANALYSIS_THREADS
                threads = max(1, min(wanted, os.cpu_count() or 1))
                engine.configure(
                    {"Threads": threads, "Hash": self._hash_mb or settings.ANALYSIS_HASH_MB}
                )
            except Exception as exc:  # noqa: BLE001 - binary missing, wrong arch...
                raise EngineUnavailable(f"Stockfish ne démarre pas : {exc}") from exc
            self._engine = engine
            logger.info("Stockfish started: %s", path)
        return self._engine

    def analyse(self, board: chess.Board, depth: int | None = None) -> dict:
        """Evaluate a position from the side to move.

        Returns {"cp", "mate", "best_uci", "best_san", "pv_san", "pv_uci", "depth"}.
        """
        depth = depth or settings.ANALYSIS_DEPTH
        if board.is_game_over():
            mated = board.is_checkmate()
            return {
                "cp": None if mated else 0,
                "mate": 0 if mated else None,
                "best_uci": None,
                "best_san": None,
                "pv_san": "",
                "pv_uci": "",
                "depth": depth,
            }
        with self._lock:
            engine = self._ensure()
            try:
                info = engine.analyse(board, chess.engine.Limit(depth=depth))
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError) as exc:
                # A dead process must not poison the next request.
                self._engine = None
                raise EngineUnavailable(f"Stockfish s'est arrêté : {exc}") from exc
        score = info["score"].pov(board.turn)
        pv = info.get("pv") or []
        best = pv[0] if pv else None
        return {
            "cp": score.score(),
            "mate": score.mate(),
            "best_uci": best.uci() if best else None,
            "best_san": board.san(best) if best else None,
            "pv_san": board.variation_san(pv[:8]) if pv else "",
            "pv_uci": " ".join(move.uci() for move in pv[:8]),
            "depth": info.get("depth", depth),
        }

    def analyse_lines(self, board: chess.Board, depth: int, multipv: int = 1) -> list[dict]:
        """The `multipv` best moves of a position, best first, from the side to move.

        Each line: {"cp", "mate", "uci", "pv_uci"}. Empty when the game is over.
        """
        if board.is_game_over():
            return []
        with self._lock:
            engine = self._ensure()
            try:
                infos = engine.analyse(board, chess.engine.Limit(depth=depth), multipv=multipv)
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError) as exc:
                self._engine = None
                raise EngineUnavailable(f"Stockfish s'est arrêté : {exc}") from exc
        lines = []
        for info in infos:
            pv = info.get("pv") or []
            if not pv:
                continue
            score = info["score"].pov(board.turn)
            lines.append(
                {
                    "cp": score.score(),
                    "mate": score.mate(),
                    "uci": pv[0].uci(),
                    "pv_uci": " ".join(move.uci() for move in pv[:8]),
                }
            )
        return lines

    def close(self) -> None:
        with self._lock:
            if self._engine is not None:
                try:
                    self._engine.quit()
                except Exception:  # noqa: BLE001 - already gone
                    pass
                self._engine = None


engine_service = EngineService()
atexit.register(engine_service.close)


def evaluate(
    board: chess.Board, depth: int | None = None, engine: EngineService | None = None
) -> PositionEval:
    """Evaluation of a position, from the cache when deep enough."""
    depth = depth or settings.ANALYSIS_DEPTH
    key = position_key(board)
    row = PositionEval.objects.filter(key=key).first()
    if row is not None and row.depth >= depth:
        return row
    result = (engine or engine_service).analyse(board, depth)
    row, _ = PositionEval.objects.update_or_create(
        key=key,
        defaults={
            "depth": result["depth"],
            "cp": result["cp"],
            "mate": result["mate"],
            "best_uci": result["best_uci"] or "",
            "best_san": result["best_san"] or "",
            "pv_san": result["pv_san"] or "",
        },
    )
    return row


def white_pov(row: PositionEval | None) -> dict | None:
    """Evaluation as chess players read it: positive is good for White."""
    if row is None:
        return None
    sign = 1 if row.key.split(" ")[1] == "w" else -1
    return {
        "cp": sign * row.cp if row.cp is not None else None,
        "mate": sign * row.mate if row.mate is not None else None,
        "depth": row.depth,
    }


def best_line(row: PositionEval) -> dict:
    """Best move and principal variation, `null` when the engine gave none."""
    return {
        "best_san": row.best_san or None,
        "best_uci": row.best_uci or None,
        "pv_san": row.pv_san or None,
    }
