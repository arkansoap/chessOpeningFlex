import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Chess, type Square } from "chess.js";

import { errorMessage } from "../api/client";
import type { Scope } from "../api/training";
import type { ActivityDay, RepertoireEntry } from "../api/types";
import Board, { type PlayedMove } from "../components/Board";
import { EmptyState, ErrorNote, PageHeader } from "../components/common";
import { useRepertoires } from "../hooks/useRepertoire";
import { useAnswer, useQuestion, useTrainingStats } from "../hooks/useTraining";
import type { Draw } from "../hooks/useTraining";
import { explorerLink, numbered, numberedMove, positionOf, squaresOf } from "../lib/chess";
import { LEVEL_LABELS, localDay, plural } from "../lib/format";

type Phase = "asking" | "correct" | "wrong";

/** My answer to one question, kept with the number of the draw it answers. */
interface Answered {
  draw: number;
  correct: boolean;
  /** The repertoire move, as the server returns it once I have answered. */
  entry: RepertoireEntry;
  /** The wrong move to flash on the board. */
  wrongMove: PlayedMove | null;
  /** Right with the move of another repertoire: its name, and the move asked. */
  credited?: { repertoire: string; asked: RepertoireEntry & { repertoire: string } };
}

const SCOPE_KEY = "chessopeningflex.training.scope";

const HINT_KEY = "chessopeningflex.training.hint";

function remember(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Not remembered, nothing more.
  }
}

/** "any", a colour, or the id of one repertoire. */
function storedScope(): Scope {
  const stored = localStorage.getItem(SCOPE_KEY);
  if (stored === "white" || stored === "black") return stored;
  const id = Number(stored);
  return stored && Number.isInteger(id) && id > 0 ? id : "any";
}

/**
 * Training: the position appears, I play my repertoire move. A right answer
 * pushes the next review further away, a wrong one brings the move back soon.
 */
export default function TrainingPage() {
  const [draw, setDraw] = useState<Draw>(() => ({ n: 0, scope: storedScope(), mode: "due" }));
  const [answered, setAnswered] = useState<Answered | null>(null);
  const [session, setSession] = useState({ asked: 0, correct: 0 });
  const next = useQuestion(draw);
  const stats = useTrainingStats();
  const repertoires = useRepertoires().data ?? [];
  // Some colour has several repertoires: the screen names them.
  const severalRepertoires = (["white", "black"] as const).some(
    (c) => repertoires.filter((rep) => rep.color === c).length > 1,
  );
  const answer = useAnswer();
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const { scope, mode } = draw;
  const question = next.data?.question ?? null;
  const remaining = next.data?.remaining ?? 0;
  // While the next question loads, the previous one stays on screen with its answer:
  // the answer on screen is the one given to the draw on screen, never to another.
  const mine = answered && answered.draw === next.data?.draw ? answered : null;
  const phase: Phase = !mine ? "asking" : mine.correct ? "correct" : "wrong";
  const entry = mine?.entry ?? null;
  const wrongMove = mine?.wrongMove ?? null;

  /** Draws the next question, possibly with another scope or mode. */
  const advance = (change: Partial<Omit<Draw, "n">> = {}) => {
    clearTimeout(timer.current);
    setDraw((d) => ({ ...d, exclude: undefined, ...change, n: d.n + 1 }));
  };
  const nextQuestion = () => advance({ exclude: question?.entry_id });
  const changeScope = (chosen: Scope) => {
    remember(SCOPE_KEY, String(chosen));
    advance({ scope: chosen });
  };
  // Off: blind review. On: the name of the opening reached, as a hint.
  const [hint, setHint] = useState(() => localStorage.getItem(HINT_KEY) === "1");
  const toggleHint = (on: boolean) => {
    remember(HINT_KEY, on ? "1" : "0");
    setHint(on);
  };

  const context = useMemo(() => (question ? positionOf(question.line) : null), [question]);

  /** `move` is what I played, or `null` when I asked to see the answer. */
  const submit = (move: PlayedMove | null) => {
    if (!question || !next.data || next.isPlaceholderData || answer.isPending) return;
    const drawn = next.data.draw;
    answer.mutate(
      // One repertoire trained: only its own move is right.
      { entryId: question.entry_id, move: move?.uci ?? "", reveal: move === null, strict: typeof scope === "number" },
      {
        onSuccess: (result) => {
          setAnswered({
            draw: drawn,
            correct: result.correct,
            entry: result.entry,
            wrongMove: result.correct ? null : move,
            credited:
              result.credited_repertoire && result.asked
                ? { repertoire: result.credited_repertoire, asked: result.asked }
                : undefined,
          });
          setSession((s) => ({ asked: s.asked + 1, correct: s.correct + (result.correct ? 1 : 0) }));
          if (result.correct) {
            // Long enough to read the note, when there is one.
            const delay = result.entry.comment || result.credited_repertoire ? 2600 : 1100;
            timer.current = setTimeout(() => advance({ exclude: question.entry_id }), delay);
          }
        },
      },
    );
  };

  const handleMove = (move: PlayedMove) => {
    if (phase === "asking") {
      submit(move);
    } else if (phase === "wrong" && mine) {
      // The answer is shown: playing it moves on, anything else flashes again.
      if (move.uci === mine.entry.move_uci) nextQuestion();
      else setAnswered({ ...mine, wrongMove: move });
    }
  };

  // After a right answer the board shows the move played.
  const shownFen = useMemo(() => {
    if (!question) return null;
    if (phase !== "correct" || !entry) return question.fen;
    const game = new Chess(question.fen);
    try {
      game.move(entry.move_san);
    } catch {
      return question.fen;
    }
    return game.fen();
  }, [question, phase, entry]);

  const expected = entry ? squaresOf(entry.move_uci) : null;
  const squareColors: Record<string, string> = {};
  if (phase === "wrong" && wrongMove) {
    squareColors[wrongMove.from] = "var(--flash-wrong)";
    squareColors[wrongMove.to] = "var(--flash-wrong)";
  }
  const lastMove: { from: Square; to: Square } | null =
    phase === "correct" && expected
      ? { from: expected[0], to: expected[1] }
      : (context?.lastMove ?? null);

  const totals = stats.data?.colors;
  return (
    <div className="page">
      <PageHeader title="Entraînement">
        {severalRepertoires && (
          <select
            className="scope-select"
            aria-label="Un seul répertoire"
            value={typeof scope === "number" ? scope : ""}
            onChange={(e) => changeScope(e.target.value ? Number(e.target.value) : "any")}
          >
            <option value="">Tous les répertoires</option>
            {repertoires.map((rep) => (
              <option key={rep.id} value={rep.id}>
                {rep.name} ({rep.color === "white" ? "Blancs" : "Noirs"})
              </option>
            ))}
          </select>
        )}
        <div className="segmented" role="group" aria-label="Répertoire à réviser">
          {(["any", "white", "black"] as const).map((s) => (
            <button
              key={s}
              type="button"
              className={`segmented__item${scope === s ? " segmented__item--active" : ""}`}
              aria-pressed={scope === s}
              onClick={() => changeScope(s)}
            >
              {s === "any" ? "Tout" : s === "white" ? "Blancs" : "Noirs"}
            </button>
          ))}
        </div>
      </PageHeader>
      <ErrorNote message={errorMessage(next.error ?? answer.error)} />

      {next.isSuccess && !question && (
        <EmptyState
          title={
            totals && totals.white.entries + totals.black.entries === 0
              ? "Le répertoire est vide"
              : "Rien à réviser pour l'instant"
          }
        >
          {totals && totals.white.entries + totals.black.entries === 0 ? (
            <>
              Commence par choisir des coups dans <Link to="/opening/repertoire?vue=outils">Répertoire › Outils</Link>.
            </>
          ) : (
            <>
              Les prochaines révisions arriveront d'elles-mêmes.{" "}
              {mode === "due" && (
                <button type="button" className="btn" onClick={() => advance({ mode: "all" })}>
                  Réviser quand même
                </button>
              )}
            </>
          )}
        </EmptyState>
      )}

      {question && shownFen && (
        <div className="explorer">
          <div className="explorer__board">
            <Board
              fen={shownFen}
              orientation={question.color}
              lastMove={lastMove}
              arrows={
                phase === "wrong" && expected
                  ? [[expected[0], expected[1], "rgba(22, 163, 74, 0.8)"]]
                  : []
              }
              squareColors={squareColors}
              onMove={phase === "correct" ? undefined : handleMove}
            />
          </div>
          <div className="explorer__panel">
            <div className={`quiz quiz--${phase}`} role="status">
              {phase === "asking" && (
                <>
                  <strong>
                    À moi de jouer avec les {question.color === "white" ? "blancs" : "noirs"}
                  </strong>
                  <span className="muted">
                    {severalRepertoires && `« ${question.repertoire} » · `}
                    {question.is_new ? "Nouveau coup" : `Niveau ${LEVEL_LABELS[question.srs_level]}`}
                  </span>
                </>
              )}
              {phase === "correct" && entry && (
                <>
                  <strong>✓ {numberedMove(entry.move_san, question.line.length)}</strong>
                  <span className="muted">Prochaine révision dans {LEVEL_LABELS[entry.srs_level]}</span>
                  {mine?.credited && (
                    <span className="muted">
                      C'est ton coup dans « {mine.credited.repertoire} ». Dans « {mine.credited.asked.repertoire} »,
                      c'est {numberedMove(mine.credited.asked.move_san, question.line.length)} : il reviendra.
                    </span>
                  )}
                </>
              )}
              {phase === "wrong" && entry && (
                <>
                  <strong>
                    ✗ Mon coup est {numberedMove(entry.move_san, question.line.length)}
                  </strong>
                  <span className="muted">Joue-le sur l'échiquier pour continuer.</span>
                </>
              )}
            </div>
            {entry?.comment && phase !== "asking" && <p className="quiz__note">{entry.comment}</p>}
            {hint && (
              <p className="quiz__hint">
                {question.opening ? (
                  <>
                    {question.opening.name} <span className="muted">{question.opening.eco}</span>
                  </>
                ) : (
                  <span className="muted">Position sans nom d'ouverture</span>
                )}
              </p>
            )}
            <p className="leak__line">{numbered(question.line) || "Position de départ"}</p>
            <label className="check">
              <input type="checkbox" checked={hint} onChange={(e) => toggleHint(e.target.checked)} />
              Indice : nom de l'ouverture
            </label>

            <div className="actions">
              {phase === "asking" && (
                <button type="button" className="btn" onClick={() => submit(null)}>
                  Voir la réponse
                </button>
              )}
              {phase !== "asking" && (
                <button type="button" className="btn btn--primary" onClick={nextQuestion}>
                  Suivant
                </button>
              )}
              <Link className="btn btn--ghost" to={explorerLink(question.line)}>
                Voir la position
              </Link>
            </div>
            <p className="muted">
              {mode === "due" ? `${plural(remaining, "coup")} dans la file` : "Révision libre de tout le répertoire"}
              {session.asked > 0 && ` · cette séance : ${session.correct} / ${session.asked}`}
              {mode === "all" && (
                <>
                  {" · "}
                  <button type="button" className="linklike" onClick={() => advance({ mode: "due" })}>
                    revenir aux révisions dues
                  </button>
                </>
              )}
            </p>
          </div>
        </div>
      )}

      {totals && stats.data && (
        <section className="card">
          <h2>Progression</h2>
          <div className="tiles">
            {(["white", "black"] as const).map((c) => (
              <div className="tile" key={c}>
                <span className="tile__value">
                  {totals[c].learned}
                  <span className="muted"> / {totals[c].entries}</span>
                </span>
                <span className="tile__label">
                  {c === "white" ? "Blancs" : "Noirs"} : coups ancrés (1 semaine ou plus) ·{" "}
                  {totals[c].new} à apprendre · {totals[c].due} à revoir
                </span>
              </div>
            ))}
          </div>
          <ActivityChart days={stats.data.days} now={stats.dataUpdatedAt} />
        </section>
      )}
    </div>
  );
}

/** Answers per day over the two weeks ending at `now` (a timestamp), right ones in green. */
function ActivityChart({ days, now }: { days: ActivityDay[]; now: number }) {
  const recent = useMemo(() => {
    const byDate = new Map(days.map((d) => [d.date, d]));
    const out: ActivityDay[] = [];
    for (let i = 13; i >= 0; i--) {
      // The server counts in local days, so the keys are local days too.
      const date = new Date(now);
      date.setDate(date.getDate() - i);
      const key = localDay(date);
      out.push(byDate.get(key) ?? { date: key, reviews: 0, correct: 0 });
    }
    return out;
  }, [days, now]);
  const max = Math.max(1, ...recent.map((d) => d.reviews));
  if (recent.every((d) => d.reviews === 0)) return null;
  return (
    <div className="activity" role="img" aria-label="Réponses par jour sur 14 jours">
      {recent.map((day) => (
        <div
          key={day.date}
          className="activity__day"
          title={`${day.date} : ${day.correct} justes sur ${day.reviews}`}
        >
          <div className="activity__bar" style={{ height: `${(100 * day.reviews) / max}%` }}>
            <div
              className="activity__correct"
              style={{ height: day.reviews ? `${(100 * day.correct) / day.reviews}%` : 0 }}
            />
          </div>
          <span className="activity__label">{day.date.slice(8)}</span>
        </div>
      ))}
    </div>
  );
}
