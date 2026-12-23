import { useState } from "react";

import { errorMessage } from "../../api/client";
import type { MissedFilters, MissedTactic, MyEval, Puzzle, TacticsStatus } from "../../api/types";
import MiniBoard from "../../components/MiniBoard";
import { EmptyState, ErrorNote, JobProgress, PageHeader } from "../../components/common";
import { useMissed, useRunScan, useStopScan, useTacticsStatus } from "../../hooks/useTactics";
import { numberedMove, squaresOf } from "../../lib/chess";
import { formatDate, PLATFORM_LABELS, plural, THEME_LABELS, TIME_CLASS_LABELS } from "../../lib/format";

const PAGE = 30;
// Seconds per game measured on the server, to say how long a whole run takes: the scan,
// plus about one missed tactic every three games checked for an exercise.
const SECONDS_PER_GAME = 3.5;

const RESULTS: Record<string, string> = { win: "gagnée", draw: "nulle", loss: "perdue" };

/**
 * "Occasions manquées": the moments of my games where a winning move was on the board
 * and I played another one. The engine scans every game once (all but bullet), in the
 * background; the list fills up as it goes. Each one is then checked deeper: when my
 * move was the only good one, it becomes an exercise, with its solution and themes.
 */
export default function MissedPage() {
  const [filters, setFilters] = useState<MissedFilters>({
    color: "",
    timeClass: "",
    sort: "cost",
    exercise: "",
  });
  const [limit, setLimit] = useState(PAGE);
  const status = useTacticsStatus();
  const missed = useMissed(filters, limit);
  const items = missed.data?.items ?? [];
  const total = missed.data?.total ?? 0;

  const update = (change: Partial<MissedFilters>) => {
    setFilters((f) => ({ ...f, ...change }));
    setLimit(PAGE);
  };

  return (
    <div className="page">
      <PageHeader title="Occasions manquées" />
      {status.data && <ScanCard status={status.data} />}
      <ErrorNote message={errorMessage(status.error ?? missed.error)} />

      <div className="filters">
        <label className="filters__period">
          Couleur
          <select value={filters.color} onChange={(e) => update({ color: e.target.value as MissedFilters["color"] })}>
            <option value="">Les deux</option>
            <option value="white">Blancs</option>
            <option value="black">Noirs</option>
          </select>
        </label>
        <label className="filters__period">
          Cadence
          <select value={filters.timeClass} onChange={(e) => update({ timeClass: e.target.value })}>
            <option value="">Toutes</option>
            {["blitz", "rapid", "classical", "daily"].map((tc) => (
              <option key={tc} value={tc}>
                {TIME_CLASS_LABELS[tc]}
              </option>
            ))}
          </select>
        </label>
        <label className="filters__period">
          Exercice
          <select
            value={filters.exercise}
            onChange={(e) => update({ exercise: e.target.value as MissedFilters["exercise"] })}
          >
            <option value="">Toutes</option>
            <option value="yes">Devenues exercice</option>
            <option value="no">Écartées ou à vérifier</option>
          </select>
        </label>
        <label className="filters__period">
          Ordre
          <select value={filters.sort} onChange={(e) => update({ sort: e.target.value as MissedFilters["sort"] })}>
            <option value="cost">Les plus coûteuses</option>
            <option value="recent">Les plus récentes</option>
          </select>
        </label>
      </div>

      {missed.data && total === 0 ? (
        <EmptyState title="Aucune occasion manquée pour l'instant">
          {status.data && status.data.scanned === 0
            ? "Lance l'analyse de tes parties : la liste se remplit au fur et à mesure."
            : "Rien avec ces filtres dans les parties déjà analysées."}
        </EmptyState>
      ) : (
        <>
          {missed.data && <p className="muted">{plural(total, "occasion manquée", "occasions manquées")}</p>}
          <ul className="cards">
            {items.map((item) => (
              <MissedCard key={item.id} item={item} />
            ))}
          </ul>
          {items.length < total && (
            <div className="actions">
              <button
                type="button"
                className="btn"
                disabled={missed.isFetching}
                onClick={() => setLimit((l) => l + PAGE)}
              >
                Voir plus ({total - items.length} de plus)
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function ScanCard({ status }: { status: TacticsStatus }) {
  const run = useRunScan();
  const stop = useStopScan();
  const running = status.job?.status === "running";
  const work = status.pending > 0 || status.to_verify > 0;
  const error = errorMessage(run.error ?? stop.error);

  if (!status.engine_available) {
    return (
      <p className="error">
        Stockfish n'est pas installé sur le serveur : lance{" "}
        <code>uv run python scripts/fetch_stockfish.py</code> dans <code>backend/</code> (voir le README).
      </p>
    );
  }
  return (
    <section className="card">
      <h2>Analyse de mes parties</h2>
      <p className="muted">
        Stockfish passe en revue chaque coup de mes parties, hors bullet, pour trouver les moments où un
        coup gagnant m'a échappé. Chaque occasion est ensuite revue plus en profondeur : quand mon coup
        était le seul bon, ou menait à un mat forcé, elle devient un exercice. Une partie n'est analysée qu'une fois ; les nouvelles
        le sont après chaque synchronisation.
      </p>
      <p>
        <strong>
          {status.scanned} / {plural(status.eligible, "partie")}
        </strong>{" "}
        analysées · {plural(status.missed, "occasion manquée", "occasions manquées")} ·{" "}
        <strong>{plural(status.puzzles, "exercice")}</strong>
        {status.to_verify > 0 && ` · ${status.to_verify} à vérifier`}
      </p>
      {status.pending > 0 && !running && (
        <p className="muted">
          {plural(status.pending, "partie")} à analyser : compte {duration(status.pending * SECONDS_PER_GAME)}
          {status.pending * SECONDS_PER_GAME > 3600 && ", plutôt à lancer le soir"}. L'analyse peut être
          arrêtée et reprise : ce qui est fait reste fait.
        </p>
      )}
      <div className="actions">
        <button
          type="button"
          className="btn btn--primary"
          disabled={running || !work || run.isPending}
          onClick={() => run.mutate()}
        >
          {running
            ? "Analyse en cours…"
            : status.pending > 0
              ? `Analyser ${plural(status.pending, "partie")}`
              : status.to_verify > 0
                ? `Préparer ${plural(status.to_verify, "exercice")}`
                : "Toutes mes parties sont analysées"}
        </button>
        {running && (
          <button type="button" className="btn btn--ghost" disabled={stop.isPending} onClick={() => stop.mutate()}>
            Arrêter
          </button>
        )}
      </div>
      <ErrorNote message={error} />
      {/* Once done, the count above already says it all. */}
      {status.job?.status !== "done" && <JobProgress job={status.job} />}
    </section>
  );
}

function MissedCard({ item }: { item: MissedTactic }) {
  const { game } = item;
  const opponent = game.opponent_elo ? `${game.opponent} (${game.opponent_elo})` : game.opponent;
  const mate = item.best.mate !== null && item.best.mate > 0;
  return (
    <li className="card leak">
      <div className="leak__board">
        <MiniBoard
          fen={item.fen}
          orientation={item.my_color}
          highlight={[...squaresOf(item.played_uci), ...squaresOf(item.best_uci)]}
        />
      </div>
      <div className="leak__intro">
        <div className="leak__head">
          <span className={`tag tag--${mate ? "blunder" : "mistake"}`}>{mate ? "mat manqué" : "gain manqué"}</span>
          <strong>
            {numberedMove(item.played_san, item.ply)} → {item.best_san}
          </strong>
        </div>
        <div className="muted">
          Contre {opponent || "?"} · {TIME_CLASS_LABELS[game.time_class] ?? game.time_class}
          {game.played_at && ` · ${formatDate(game.played_at)}`}
          {RESULTS[game.my_result] && ` · ${RESULTS[game.my_result]}`}
        </div>
      </div>
      <div className="leak__body">
        <p>
          J'ai joué <strong>{numberedMove(item.played_san, item.ply)}</strong> ({myEval(item.played)}).
          <br />
          Il y avait <strong>{numberedMove(item.best_san, item.ply)}</strong> ({myEval(item.best)}){" "}
          <span className="muted">(−{Math.round(item.cost)} points d'espérance de gain)</span>.
        </p>
        <PuzzleInfo puzzle={item.puzzle} pv={item.pv_san} />
        {game.url && (
          <div className="actions">
            <a className="btn btn--ghost" href={game.url} target="_blank" rel="noreferrer">
              Voir la partie sur {PLATFORM_LABELS[game.platform] ?? game.platform}
            </a>
          </div>
        )}
      </div>
    </li>
  );
}

/** What the deeper check made of it: an exercise, with its themes and solution, or not. */
function PuzzleInfo({ puzzle, pv }: { puzzle: Puzzle | null; pv: string }) {
  if (puzzle?.valid) {
    return (
      <div className="puzzle-info">
        <div className="puzzle-info__themes">
          <span className="tag tag--ok">exercice</span>
          {puzzle.themes.length > 0 ? (
            puzzle.themes.map((theme) => (
              <span key={theme} className="tag">
                {THEME_LABELS[theme] ?? theme}
              </span>
            ))
          ) : (
            <span className="tag">Autre</span>
          )}
        </div>
        <p className="muted leak__pv">Solution : {puzzle.solution_san}</p>
      </div>
    );
  }
  return (
    <>
      {pv && <p className="muted leak__pv">Suite : {pv}</p>}
      <p className="muted">
        {puzzle ? `Pas un exercice : ${puzzle.reason}.` : "Pas encore vérifiée pour en faire un exercice."}
      </p>
    </>
  );
}

/** "+3,1" or "mat en 2", from my side. */
function myEval(e: MyEval): string {
  if (e.mate !== null) {
    if (e.mate > 0) return `mat en ${e.mate}`;
    if (e.mate < 0) return `mat contre moi en ${-e.mate}`;
    return "mat";
  }
  if (e.cp === null) return "?";
  const pawns = (e.cp / 100).toFixed(1).replace(".", ",");
  return e.cp > 0 ? `+${pawns}` : pawns;
}

/** "environ 8 h", "environ 20 min". */
function duration(seconds: number): string {
  if (seconds >= 3600) return `environ ${Math.round(seconds / 3600)} h`;
  return `environ ${Math.max(1, Math.round(seconds / 60))} min`;
}
