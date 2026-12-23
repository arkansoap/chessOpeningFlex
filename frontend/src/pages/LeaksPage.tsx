import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import MiniBoard from "../components/MiniBoard";
import {
  ColorToggle,
  EmptyState,
  ErrorNote,
  FillNote,
  FiltersBar,
  PageHeader,
  ResultBar,
  Tabs,
} from "../components/common";
import { errorMessage } from "../api/client";
import type { Leak } from "../api/types";
import { useAnalysisStatus, useLeaks } from "../hooks/useAnalysis";
import { useActiveRepertoire, useSetMove } from "../hooks/useRepertoire";
import { useSettings } from "../hooks/useSettings";
import { explorerLink, numbered, numberedMove, squaresOf } from "../lib/chess";
import { formatDate, LEVEL_LABELS, plural, severityClass } from "../lib/format";

const THRESHOLDS = [
  { value: 5, label: "Imprécisions et plus" },
  { value: 10, label: "Erreurs et gaffes" },
  { value: 15, label: "Gaffes seulement" },
];

type View = "a-corriger" | "corrigees";

/**
 * "Mes fuites": the moves I keep playing although the engine rates them
 * clearly below its best move, most costly first. A leak leaves the list once
 * another move is in my repertoire, and comes back as a relapse if a later
 * game still has the leaking move.
 */
export default function LeaksPage() {
  const { color, filters, leaks: thresholds, setLeaks } = useSettings();
  const { minLoss, minGames } = thresholds;
  const [params, setParams] = useSearchParams();
  const view: View = params.get("vue") === "corrigees" ? "corrigees" : "a-corriger";
  const [showFilters, setShowFilters] = useState(false);
  const status = useAnalysisStatus();
  const leaks = useLeaks(color, filters, minLoss, minGames);
  const setMove = useSetMove();
  const repertoires = useActiveRepertoire(color);

  /** The repertoire the correction goes to: the one leading to the position, else the active one. */
  const targetOf = (leak: Leak) =>
    repertoires.list.find((rep) => rep.id === leak.target_repertoire_id) ?? repertoires.active;

  // The engine's move becomes my repertoire move; the list refreshes by itself.
  const adopt = (leak: Leak) => {
    const target = targetOf(leak);
    if (target) setMove.mutate({ repertoireId: target.id, line: leak.line, move: leak.best_uci, source: "leak" });
  };

  const all = leaks.data?.leaks ?? [];
  const items = all.filter((leak) => (view === "corrigees") === (leak.status === "fixed"));
  const counts = leaks.data?.counts;
  const filtered = (minLoss !== 5 ? 1 : 0) + (minGames !== 2 ? 1 : 0);

  return (
    <div className="page">
      <PageHeader title="Mes fuites">
        <ColorToggle />
        <button
          type="button"
          className={`btn btn--ghost${showFilters ? " btn--active" : ""}`}
          aria-expanded={showFilters}
          onClick={() => setShowFilters((s) => !s)}
        >
          Filtres
          {filtered > 0 && <span className="badge">{filtered}</span>}
        </button>
      </PageHeader>
      {showFilters && <FiltersBar />}
      <div className="filters" hidden={!showFilters}>
        <label className="filters__period">
          Gravité
          <select
            value={minLoss}
            onChange={(e) => setLeaks({ ...thresholds, minLoss: Number(e.target.value) })}
          >
            {THRESHOLDS.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="filters__period">
          Joué au moins
          <select
            value={minGames}
            onChange={(e) => setLeaks({ ...thresholds, minGames: Number(e.target.value) })}
          >
            {[2, 3, 5, 10].map((n) => (
              <option key={n} value={n}>
                {n} fois
              </option>
            ))}
          </select>
        </label>
      </div>

      <Tabs<View>
        items={[
          { id: "a-corriger", label: "À corriger", badge: counts && counts.open + counts.relapse },
          { id: "corrigees", label: "Corrigées", badge: counts?.fixed },
        ]}
        value={view}
        onChange={(v) => setParams(v === "corrigees" ? { vue: v } : {}, { replace: true })}
      />

      <ErrorNote message={errorMessage(setMove.error ?? leaks.error)} />
      <FillNote report={setMove.data?.filled} />
      {status.data && status.data.pending > 0 && (
        <p className="note">
          {plural(status.data.pending, "position")} de mes parties{" "}
          {status.data.pending > 1 ? "ne sont pas encore analysées" : "n'est pas encore analysée"} :
          lance l'analyse depuis l'<Link to="/">accueil</Link> pour une liste complète.
        </p>
      )}

      {leaks.data && items.length === 0 && view === "corrigees" && (
        <EmptyState title="Aucune fuite corrigée pour l'instant">
          Une fuite arrive ici dès qu'un autre coup est dans ton répertoire pour cette position.
        </EmptyState>
      )}
      {leaks.data && items.length === 0 && view === "a-corriger" && (
        <EmptyState
          title={all.length > 0 ? "Toutes tes fuites sont corrigées" : "Aucune fuite à ce niveau de gravité"}
        >
          {all.length > 0
            ? "Elles sont dans l'onglet Corrigées. Une fuite revient ici si tu rejoues le mauvais coup en partie."
            : status.data && status.data.total === 0
              ? "Importe d'abord tes parties depuis l'accueil."
              : "Soit tes coups répétés tiennent la route, soit l'analyse n'a pas encore tourné."}
        </EmptyState>
      )}

      <ul className="cards">
        {items.map((leak) => (
          <LeakCard
            key={`${leak.key}-${leak.move.uci}`}
            leak={leak}
            onAdopt={() => adopt(leak)}
            busy={setMove.isPending}
            target={repertoires.several ? targetOf(leak)?.name : undefined}
          />
        ))}
      </ul>
    </div>
  );
}

function LeakCard({
  leak,
  onAdopt,
  busy,
  target,
}: {
  leak: Leak;
  onAdopt: () => void;
  busy: boolean;
  /** Name of the repertoire the correction goes to, when there are several. */
  target?: string;
}) {
  const into = target ? ` dans « ${target} »` : "";
  const { color } = useSettings();
  const ply = leak.line.length;
  const fixedByBest = leak.status !== "open" && leak.repertoire_move === leak.best_san;
  return (
    <li className="card leak">
      <Link to={explorerLink(leak.line)} className="leak__board" title="Ouvrir dans l'arbre">
        <MiniBoard
          line={leak.line}
          orientation={color}
          highlight={[...squaresOf(leak.move.uci), ...squaresOf(leak.best_uci)]}
        />
      </Link>
      <div className="leak__intro">
        <div className="leak__head">
          {leak.status === "relapse" && <span className="tag tag--blunder">rechute</span>}
          <span className={`tag tag--${severityClass(leak.severity)}`}>{leak.severity}</span>
          <strong>
            {numberedMove(leak.move.san, ply)} → {leak.best_san}
          </strong>
        </div>
        <div className="muted">{leak.opening ?? "Ouverture sans nom"}</div>
        <p className="leak__line">{numbered(leak.line) || "Position de départ"}</p>
      </div>
      <div className="leak__body">
        <p>
          Je joue <strong>{numberedMove(leak.move.san, ply)}</strong> —{" "}
          {plural(leak.move.games, "partie")} sur {leak.position_games}, score{" "}
          {Math.round(leak.move.score)} %.
          <br />
          Stockfish préfère <strong>{numberedMove(leak.best_san, ply)}</strong> :{" "}
          {leak.loss_cp !== null
            ? `mon coup perd ${(leak.loss_cp / 100).toFixed(1).replace(".", ",")} pion`
            : "mon coup laisse passer un mat"}{" "}
          <span className="muted">(−{Math.round(leak.loss)} points d'espérance de gain)</span>.
        </p>
        <div className="leak__bar">
          <ResultBar wins={leak.move.wins} draws={leak.move.draws} losses={leak.move.losses} />
        </div>
        {leak.pv_san && <p className="muted leak__pv">Suite : {leak.pv_san}</p>}
        {leak.status === "relapse" && (
          <p className="rep-box__warning">
            Corrigée le {formatDate(leak.fixed_at)} avec {leak.repertoire_move}, mais rejouée en
            partie le {formatDate(leak.move.last_played)}.
          </p>
        )}
        <div className="actions">
          {leak.status !== "open" && leak.repertoire_move && (
            <span className="tag tag--ok">
              ★ {numberedMove(leak.repertoire_move, ply)} au répertoire
              {target && leak.fixed_in ? ` « ${leak.fixed_in} »` : ""} depuis le {formatDate(leak.fixed_at)}
              {leak.repertoire_level !== null &&
                ` · révision : ${LEVEL_LABELS[Math.min(leak.repertoire_level, 8)]}`}
            </span>
          )}
          {!fixedByBest && (
            <button
              type="button"
              className={`btn ${leak.status === "open" ? "btn--primary" : "btn--ghost"}`}
              disabled={busy}
              onClick={onAdopt}
            >
              ★{" "}
              {leak.status === "open"
                ? `Mettre ${leak.best_san}${into || " dans mon répertoire"}`
                : `Le remplacer par ${leak.best_san}${into}`}
            </button>
          )}
          <Link className="btn btn--ghost" to={explorerLink(leak.line)}>
            Voir la position
          </Link>
          {leak.move.last_played && leak.status !== "relapse" && (
            <span className="muted">Dernière fois : {formatDate(leak.move.last_played)}</span>
          )}
        </div>
        {leak.status === "open" && leak.still_in.length > 0 && (
          <p className="muted">
            {target
              ? `Ce coup est aujourd'hui celui de « ${leak.still_in.join(" », « ")} » : le remplacer corrige la fuite.`
              : "Ce coup est aujourd'hui celui de ton répertoire : le remplacer corrige la fuite."}
          </p>
        )}
      </div>
    </li>
  );
}
