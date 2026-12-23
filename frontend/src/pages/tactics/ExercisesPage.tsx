import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Chess, type Square } from "chess.js";

import { errorMessage } from "../../api/client";
import type { Exercise, ExerciseFilters, ExerciseMode, ExerciseTheme } from "../../api/types";
import Board, { type PlayedMove } from "../../components/Board";
import EngineAnalysis from "../../components/EngineAnalysis/EngineAnalysis";
import { EmptyState, ErrorNote, PageHeader } from "../../components/common";
import { useExercise, useRecordAttempt, type ExerciseDraw } from "../../hooks/useTactics";
import { squaresOf } from "../../lib/chess";
import {
  EXERCISE_LEVEL_LABELS,
  formatDate,
  PLATFORM_LABELS,
  plural,
  THEME_LABELS,
  TIME_CLASS_LABELS,
} from "../../lib/format";
import { checkMate } from "../../lib/mateCheck";

/**
 * - playing: my move is expected;
 * - waiting: the opponent replies, or the engine checks a mate other than the solution's;
 * - wrong: my last move was not good, it was taken back, I may try again;
 * - solved / revealed: over, the board is free to go through the line and analyse it.
 */
type Phase = "playing" | "waiting" | "wrong" | "solved" | "revealed";

interface Progress {
  /** The draw it belongs to: a new exercise starts from scratch. */
  draw: number;
  /** Moves played from the start position, mine and the replies, in UCI. */
  moves: string[];
  /** Still on the stored solution (otherwise on another mate checked by the engine). */
  onSolution: boolean;
  phase: Phase;
  /** A mistake or the solution shown: the attempt counts as missed. */
  failed: boolean;
  recorded: boolean;
  /** Mated, but more slowly than the solution. */
  slower: boolean;
  wrongMove: PlayedMove | null;
  /** Review level after the attempt, once the server answered. */
  level: number | null;
}

/** The line shown once the exercise is over, and the move it stands at. */
interface Review {
  draw: number;
  line: string[];
  at: number;
  /** Playing the solution move by move, until I touch anything. */
  autoplay: boolean;
}

const REPLY_DELAY_MS = 450;
const AUTOPLAY_MS = 900;
const FILTERS_KEY = "chessopeningflex.exercises.filters";
const RESULTS: Record<string, string> = { win: "gagnée", draw: "nulle", loss: "perdue" };
const MODES: [ExerciseMode, string][] = [
  ["due", "À revoir"],
  ["new", "Nouveaux"],
  ["all", "Tous"],
];

function storedFilters(): ExerciseFilters {
  const fallback: ExerciseFilters = { theme: "", timeClass: "", mode: "due" };
  try {
    return { ...fallback, ...(JSON.parse(localStorage.getItem(FILTERS_KEY) ?? "{}") as Partial<ExerciseFilters>) };
  } catch {
    return fallback;
  }
}

function play(board: Chess, uci: string) {
  return board.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

/** The position after these moves. */
function fenAfter(start: string, moves: string[]): string {
  const board = new Chess(start);
  for (const uci of moves) play(board, uci);
  return board.fen();
}

/** The moves in SAN, numbered from the move of the exercise: "22… Qg6", "23. Kh1". */
function labelled(exercise: Exercise, moves: string[]): string[] {
  const board = new Chess(exercise.fen);
  return moves.map((uci, i) => {
    const ply = exercise.ply + i;
    const san = play(board, uci).san;
    const number = Math.floor(ply / 2) + 1;
    if (ply % 2 === 0) return `${number}. ${san}`;
    return i === 0 ? `${number}… ${san}` : san;
  });
}

/**
 * Tactics exercises from my own games: the position where I missed a winning move, my
 * side of the board. A good move is answered by the opponent's best reply until the end
 * of the solution; a bad one is taken back and the exercise counts as missed. Then the
 * line can be gone through and analysed with the engine, next to the game it comes from.
 */
export default function ExercisesPage() {
  const [draw, setDraw] = useState<ExerciseDraw>(() => ({ n: 0, filters: storedFilters() }));
  const [progress, setProgress] = useState<Progress | null>(null);
  const [review, setReview] = useState<Review | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [session, setSession] = useState({ done: 0, solved: 0 });
  const next = useExercise(draw);
  const attempt = useRecordAttempt();
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // The draw on screen, read by the callbacks that come back after a delay.
  const current = useRef(-1);
  useEffect(() => () => clearTimeout(timer.current), []);

  const exercise = next.data?.exercise ?? null;
  const drawn = next.data?.draw ?? -1;
  useEffect(() => {
    current.current = drawn;
  }, [drawn]);
  const fresh: Progress = {
    draw: drawn,
    moves: [],
    onSolution: true,
    phase: "playing",
    failed: false,
    recorded: false,
    slower: false,
    wrongMove: null,
    level: null,
  };
  const state = progress && progress.draw === drawn ? progress : fresh;
  const shownReview = review && review.draw === drawn ? review : null;
  const over = state.phase === "solved" || state.phase === "revealed";
  const { filters } = draw;

  // The solution played by itself after "Voir la solution".
  useEffect(() => {
    if (!shownReview?.autoplay || shownReview.at >= shownReview.line.length) return;
    const id = setTimeout(
      () => setReview((r) => r && { ...r, at: r.at + 1, autoplay: r.at + 1 < r.line.length }),
      AUTOPLAY_MS,
    );
    return () => clearTimeout(id);
  }, [shownReview]);

  const advance = (change: Partial<Omit<ExerciseDraw, "n">> = {}) => {
    clearTimeout(timer.current);
    setAnalysing(false);
    setDraw((d) => ({ ...d, exclude: undefined, ...change, n: d.n + 1 }));
  };
  const changeFilters = (change: Partial<ExerciseFilters>) => {
    const chosen = { ...filters, ...change };
    try {
      localStorage.setItem(FILTERS_KEY, JSON.stringify(chosen));
    } catch {
      // Not remembered, nothing more.
    }
    advance({ filters: chosen });
  };
  const nextExercise = () => advance({ exclude: exercise?.id });

  /** Records the attempt once; the level it gives is shown when the server answers. */
  const record = (base: Progress, success: boolean, slower = false): Progress => {
    if (base.recorded || !exercise) return base;
    const forDraw = base.draw;
    attempt.mutate(
      { id: exercise.id, success, slower },
      {
        onSuccess: (result) =>
          setProgress((p) => (p && p.draw === forDraw ? { ...p, level: result.srs_level } : p)),
      },
    );
    setSession((s) => ({ done: s.done + 1, solved: s.solved + (success ? 1 : 0) }));
    return { ...base, recorded: true };
  };

  const finish = (base: Progress, moves: string[], slower: boolean) => {
    const done = { ...base, moves, phase: "solved" as const, slower, wrongMove: null };
    setProgress(base.failed ? done : record(done, true, slower));
    setReview({ draw: base.draw, line: moves, at: moves.length, autoplay: false });
  };

  const wrong = (base: Progress, move: PlayedMove) => {
    setProgress(record({ ...base, phase: "wrong", failed: true, wrongMove: move }, false));
  };

  const handleMove = async (move: PlayedMove) => {
    if (!exercise || (state.phase !== "playing" && state.phase !== "wrong")) return;
    const solution = exercise.moves_uci;
    const index = state.moves.length;
    const base = { ...state, wrongMove: null };
    const mySolutionMoves = Math.ceil(solution.length / 2);
    const myMoves = index / 2 + 1;

    if (state.onSolution && move.uci === solution[index]) {
      const moves = [...state.moves, move.uci];
      if (index + 1 >= solution.length) return finish(base, moves, false);
      setProgress({ ...base, moves, phase: "waiting" });
      const forDraw = base.draw;
      timer.current = setTimeout(() => {
        setProgress((p) =>
          p && p.draw === forDraw ? { ...p, moves: [...moves, solution[index + 1]], phase: "playing" } : p,
        );
      }, REPLY_DELAY_MS);
      return;
    }

    const board = new Chess(fenAfter(exercise.fen, state.moves));
    play(board, move.uci);
    const moves = [...state.moves, move.uci];
    // Another mate on the spot is always right.
    if (board.isCheckmate()) return finish(base, moves, myMoves > mySolutionMoves);
    if (!exercise.mate) return wrong(base, move);

    // Another way to mate? The engine says whether the mate is still forced.
    setProgress({ ...base, moves, phase: "waiting" });
    try {
      const check = await checkMate(board.fen(), exercise.my_color);
      if (current.current !== base.draw) return;
      if (check.mateIn !== null && check.reply) {
        setProgress({ ...base, moves: [...moves, check.reply], onSolution: false, phase: "playing" });
        return;
      }
    } catch {
      if (current.current !== base.draw) return;
    }
    wrong(base, move);
  };

  const reveal = () => {
    if (!exercise) return;
    clearTimeout(timer.current);
    setProgress(record({ ...state, phase: "revealed", failed: true, wrongMove: null }, false));
    setReview({ draw: state.draw, line: exercise.moves_uci, at: 0, autoplay: true });
  };

  // What the board shows.
  const shownMoves = over && shownReview ? shownReview.line.slice(0, shownReview.at) : state.moves;
  const shownKey = shownMoves.join(" ");
  const shownFen = useMemo(
    () => (exercise ? fenAfter(exercise.fen, shownKey ? shownKey.split(" ") : []) : null),
    [exercise, shownKey],
  );
  const last = shownMoves.length > 0 ? shownMoves[shownMoves.length - 1] : exercise?.last_move;
  const lastMove: { from: Square; to: Square } | null = last
    ? { from: squaresOf(last)[0], to: squaresOf(last)[1] }
    : null;
  const squareColors: Record<string, string> = {};
  if (state.phase === "wrong" && state.wrongMove) {
    squareColors[state.wrongMove.from] = "var(--flash-wrong)";
    squareColors[state.wrongMove.to] = "var(--flash-wrong)";
  }

  /** Once over, a move on the board starts a variation from the move shown. */
  const exploreMove = (move: PlayedMove) => {
    setReview((r) => r && { ...r, line: [...r.line.slice(0, r.at), move.uci], at: r.at + 1, autoplay: false });
  };
  const goTo = (at: number) => setReview((r) => r && { ...r, at: Math.max(0, Math.min(at, r.line.length)), autoplay: false });

  const counts = next.data?.counts;
  const remaining = next.data?.remaining ?? 0;
  return (
    <div className="page">
      <PageHeader title="Exercices">
        <div className="segmented" role="group" aria-label="Exercices à faire">
          {MODES.map(([mode, label]) => (
            <button
              key={mode}
              type="button"
              className={`segmented__item${filters.mode === mode ? " segmented__item--active" : ""}`}
              aria-pressed={filters.mode === mode}
              onClick={() => changeFilters({ mode })}
            >
              {label}
            </button>
          ))}
        </div>
      </PageHeader>

      <div className="filters">
        <label className="filters__period">
          Thème
          <select value={filters.theme} onChange={(e) => changeFilters({ theme: e.target.value as ExerciseTheme | "" })}>
            <option value="">Tous</option>
            {Object.entries(THEME_LABELS).map(([theme, label]) => (
              <option key={theme} value={theme}>
                {label}
              </option>
            ))}
            <option value="other">Autre (sans thème)</option>
          </select>
        </label>
        <label className="filters__period">
          Cadence
          <select value={filters.timeClass} onChange={(e) => changeFilters({ timeClass: e.target.value })}>
            <option value="">Toutes</option>
            {["blitz", "rapid", "classical", "daily"].map((tc) => (
              <option key={tc} value={tc}>
                {TIME_CLASS_LABELS[tc]}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ErrorNote message={errorMessage(next.error ?? attempt.error)} />

      {next.isSuccess && !exercise && (
        <EmptyState title={counts?.total ? "Rien à revoir pour l'instant" : "Pas encore d'exercice"}>
          {counts?.total ? (
            <>
              Les prochains reviendront d'eux-mêmes.{" "}
              {filters.mode !== "all" && (
                <button type="button" className="btn" onClick={() => changeFilters({ mode: "all" })}>
                  Les refaire quand même
                </button>
              )}
            </>
          ) : filters.theme || filters.timeClass ? (
            "Aucun exercice avec ces filtres."
          ) : (
            <>
              Les exercices viennent des tactiques manquées dans mes parties : lance l'analyse dans{" "}
              <Link to="/tactique/occasions">Occasions manquées</Link>.
            </>
          )}
        </EmptyState>
      )}

      {exercise && shownFen && (
        <div className="explorer">
          <div className="explorer__board">
            <Board
              fen={shownFen}
              orientation={exercise.my_color}
              lastMove={lastMove}
              squareColors={squareColors}
              onMove={
                over ? exploreMove : state.phase === "playing" || state.phase === "wrong" ? handleMove : undefined
              }
            />
          </div>
          <div className="explorer__panel">
            <Status exercise={exercise} state={state} />
            {over && shownReview && (
              <LineNav exercise={exercise} review={shownReview} goTo={goTo} />
            )}
            <div className="actions">
              {!over && (
                <button type="button" className="btn" disabled={state.phase === "waiting"} onClick={reveal}>
                  Voir la solution
                </button>
              )}
              {over && (
                <>
                  <button type="button" className="btn btn--primary" onClick={nextExercise}>
                    Exercice suivant
                  </button>
                  <button
                    type="button"
                    className="btn btn--ghost"
                    aria-pressed={analysing}
                    onClick={() => setAnalysing((on) => !on)}
                  >
                    {analysing ? "Fermer l'analyse" : "Analyser"}
                  </button>
                  {shownReview && shownReview.line.join(" ") !== exercise.moves_uci.join(" ") && (
                    <button
                      type="button"
                      className="btn btn--ghost"
                      onClick={() => setReview({ draw: drawn, line: exercise.moves_uci, at: 0, autoplay: false })}
                    >
                      Revenir à la solution
                    </button>
                  )}
                </>
              )}
            </div>
            {over && analysing && <EngineAnalysis fen={shownFen} multiPv={3} height={200} />}
            {over && <GameRecap exercise={exercise} />}
            <p className="muted">
              {filters.mode === "all"
                ? `${plural(counts?.total ?? 0, "exercice")} en révision libre`
                : `${plural(remaining, "exercice")} dans la file`}
              {counts && ` · ${counts.due} à revoir · ${plural(counts.new, "nouveau", "nouveaux")}`}
              {session.done > 0 && ` · cette séance : ${session.solved} / ${session.done}`}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}

function Status({ exercise, state }: { exercise: Exercise; state: Progress }) {
  const side = exercise.my_color === "white" ? "blancs" : "noirs";
  const next =
    state.level === null ? null : state.failed ? "Revient demain" : `Prochaine révision dans ${EXERCISE_LEVEL_LABELS[state.level]}`;
  switch (state.phase) {
    case "playing":
      return (
        <div className="quiz" role="status">
          <strong>
            {state.moves.length === 0 ? `À toi avec les ${side} : trouve le coup gagnant` : "Bien. Continue."}
          </strong>
          <span className="muted">
            {exercise.is_new ? "Nouvel exercice" : `Niveau ${EXERCISE_LEVEL_LABELS[exercise.srs_level] || "à revoir"}`}
            {state.failed && " · compté comme raté"}
          </span>
        </div>
      );
    case "waiting":
      return (
        <div className="quiz" role="status">
          <strong>…</strong>
          <span className="muted">{state.onSolution ? "L'adversaire répond." : "Le moteur vérifie le mat."}</span>
        </div>
      );
    case "wrong":
      return (
        <div className="quiz quiz--wrong" role="status">
          <strong>✗ Pas ça</strong>
          <span className="muted">Le coup est annulé : réessaie, ou regarde la solution. Exercice compté comme raté.</span>
        </div>
      );
    case "solved":
      return (
        <div className={`quiz quiz--${state.failed ? "wrong" : "correct"}`} role="status">
          <strong>{state.failed ? "Trouvé, mais après une erreur" : "✓ Réussi"}</strong>
          {state.slower && <span>Il y avait plus court : {exercise.solution_san}</span>}
          <ThemeTags exercise={exercise} />
          {next && <span className="muted">{next}</span>}
        </div>
      );
    case "revealed":
      return (
        <div className="quiz quiz--wrong" role="status">
          <strong>Solution : {exercise.solution_san}</strong>
          <ThemeTags exercise={exercise} />
          {next && <span className="muted">{next}</span>}
        </div>
      );
  }
}

function ThemeTags({ exercise }: { exercise: Exercise }) {
  return (
    <span className="puzzle-info__themes">
      {exercise.themes.length > 0 ? (
        exercise.themes.map((theme) => (
          <span key={theme} className="tag">
            {THEME_LABELS[theme] ?? theme}
          </span>
        ))
      ) : (
        <span className="tag">Autre</span>
      )}
    </span>
  );
}

/** The line once the exercise is over: each move goes to its position, arrows step through. */
function LineNav({ exercise, review, goTo }: { exercise: Exercise; review: Review; goTo: (at: number) => void }) {
  const sans = useMemo(() => labelled(exercise, review.line), [exercise, review.line]);
  return (
    <div className="line-nav">
      <div className="line-nav__buttons" role="group" aria-label="Parcourir la ligne">
        <button type="button" className="btn btn--ghost" aria-label="Début" onClick={() => goTo(0)}>
          ⏮
        </button>
        <button type="button" className="btn btn--ghost" aria-label="Coup précédent" onClick={() => goTo(review.at - 1)}>
          ←
        </button>
        <button type="button" className="btn btn--ghost" aria-label="Coup suivant" onClick={() => goTo(review.at + 1)}>
          →
        </button>
        <button type="button" className="btn btn--ghost" aria-label="Fin" onClick={() => goTo(review.line.length)}>
          ⏭
        </button>
      </div>
      <p className="line-nav__moves">
        {sans.map((san, i) => (
          <button
            key={i}
            type="button"
            className={`line-nav__move${i + 1 === review.at ? " line-nav__move--current" : ""}`}
            onClick={() => goTo(i + 1)}
          >
            {san}
          </button>
        ))}
      </p>
    </div>
  );
}

function GameRecap({ exercise }: { exercise: Exercise }) {
  const { game } = exercise;
  const opponent = game.opponent_elo ? `${game.opponent} (${game.opponent_elo})` : game.opponent;
  const myMove =
    exercise.played_san &&
    (exercise.ply % 2 === 0
      ? `${exercise.move_number}. ${exercise.played_san}`
      : `${exercise.move_number}… ${exercise.played_san}`);
  return (
    <div className="card game-recap">
      <strong>La partie</strong>
      <span className="muted">
        Contre {opponent || "?"} · {TIME_CLASS_LABELS[game.time_class] ?? game.time_class}
        {game.played_at && ` · ${formatDate(game.played_at)}`}
        {RESULTS[game.my_result] && ` · ${RESULTS[game.my_result]}`}
      </span>
      {myMove && <span>J'avais joué {myMove}.</span>}
      {game.url && (
        <a href={game.url} target="_blank" rel="noreferrer">
          Voir la partie sur {PLATFORM_LABELS[game.platform] ?? game.platform}
        </a>
      )}
    </div>
  );
}
