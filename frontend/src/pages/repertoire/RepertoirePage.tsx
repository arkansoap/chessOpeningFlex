import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ColorToggle, ErrorNote, PageHeader, Tabs } from "../../components/common";
import { errorMessage } from "../../api/client";
import type { RepertoireSummary } from "../../api/types";
import { useActiveRepertoire, useCoverage, useRepertoire } from "../../hooks/useRepertoire";
import { useSettings } from "../../hooks/useSettings";
import { percent } from "../../lib/format";
import EntriesList from "./EntriesList";
import GapsList from "./GapsList";
import ManageRepertoires from "./ManageRepertoires";
import RepertoireTreeView from "./RepertoireTreeView";
import ReviewList from "./ReviewList";
import Tools from "./Tools";

type View = "trous" | "parties" | "coups" | "outils";
const VIEWS: View[] = ["trous", "parties", "coups", "outils"];
const ALL = "tous";

/**
 * My repertoires for one colour: how well they cover my real games, where they
 * stop, where I strayed from them, and the tools to grow them. With several
 * repertoires, the screen shows one of them (the active one) or all together.
 */
export default function RepertoirePage() {
  const { color, filters } = useSettings();
  const [params, setParams] = useSearchParams();
  const requested = params.get("vue") as View | null;
  const view: View = requested && VIEWS.includes(requested) ? requested : "trous";
  const asList = params.get("affichage") === "liste";
  const [managing, setManaging] = useState(false);

  const reps = useActiveRepertoire(color);
  const all = reps.several && params.get("rep") === ALL;
  const selected = all ? undefined : reps.active;
  const coverage = useCoverage(color, filters, selected?.id);
  const cov = coverage.data;

  /** Changes some parameters of the address and keeps the others. */
  const update = (changes: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [name, value] of Object.entries(changes)) {
      if (value === null) next.delete(name);
      else next.set(name, value);
    }
    setParams(next, { replace: true });
  };
  const pick = (value: string) => {
    if (value === ALL) {
      update({ rep: ALL });
    } else {
      reps.setActive(Number(value));
      update({ rep: null });
    }
  };

  const shown: RepertoireSummary[] = all ? reps.list : selected ? [selected] : [];
  const entries = shown.reduce((sum, rep) => sum + rep.entries, 0);
  const toReview = shown.reduce((sum, rep) => sum + rep.new + rep.due, 0);
  const othersOf = (rep: RepertoireSummary) => reps.list.filter((other) => other.id !== rep.id);

  return (
    <div className="page">
      <PageHeader title="Répertoire">
        <ColorToggle />
        <button
          type="button"
          className={`btn btn--ghost${managing ? " btn--active" : ""}`}
          aria-expanded={managing}
          onClick={() => setManaging((m) => !m)}
        >
          Gérer
        </button>
      </PageHeader>
      {managing && <ManageRepertoires color={color} onClose={() => setManaging(false)} />}
      {reps.several && (
        <label className="filters__period rep-picker">
          Répertoire
          <select value={all ? ALL : (selected?.id ?? "")} onChange={(e) => pick(e.target.value)}>
            <option value={ALL}>Tous ({reps.list.length})</option>
            {reps.list.map((rep) => (
              <option key={rep.id} value={rep.id}>
                {rep.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <ErrorNote message={errorMessage(coverage.error)} />

      <div className="tiles">
        <div className="tile">
          <span className="tile__value">{reps.list.length ? entries : "–"}</span>
          <span className="tile__label">
            coups choisis
            {toReview > 0 ? ` · ${toReview} à réviser` : ""}
          </span>
        </div>
        <div className="tile">
          <span className="tile__value">{cov ? cov.average_followed.toLocaleString("fr-FR") : "–"}</span>
          <span className="tile__label">de mes coups par partie, en moyenne, suivent le répertoire</span>
        </div>
        <div className="tile">
          <span className="tile__value">{cov ? percent(cov.with_deviation, cov.games) : "–"}</span>
          <span className="tile__label">
            des parties où j'ai joué autre chose que mon coup de répertoire
          </span>
        </div>
      </div>

      <Tabs<View>
        items={[
          { id: "trous", label: "Trous", badge: cov?.gaps.length },
          { id: "parties", label: "Dernières parties" },
          { id: "coups", label: "Mes coups", badge: entries || undefined },
          { id: "outils", label: "Outils" },
        ]}
        value={view}
        onChange={(v) => update({ vue: v === "trous" ? null : v, affichage: null })}
      />

      {view === "trous" && <GapsList coverage={cov} target={selected} />}
      {view === "parties" && <ReviewList repertoireId={selected?.id} />}
      {view === "coups" && (
        <>
          <div className="segmented segmented--start" role="group" aria-label="Affichage de mes coups">
            {(["arbre", "liste"] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                className={`segmented__item${asList === (mode === "liste") ? " segmented__item--active" : ""}`}
                aria-pressed={asList === (mode === "liste")}
                onClick={() => update({ affichage: mode === "liste" ? "liste" : null })}
              >
                {mode === "arbre" ? "Arbre" : "Liste"}
              </button>
            ))}
          </div>
          {shown.map((rep) => (
            <section key={rep.id} className="rep-section">
              {all && <h2 className="rtree__heading">{rep.name}</h2>}
              {asList ? (
                <RepertoireEntries id={rep.id} />
              ) : (
                <RepertoireTreeView repertoire={rep} others={othersOf(rep)} />
              )}
            </section>
          ))}
        </>
      )}
      {view === "outils" && reps.active && (
        <Tools repertoire={selected ?? reps.active} several={reps.several} />
      )}
    </div>
  );
}

function RepertoireEntries({ id }: { id: number }) {
  const rep = useRepertoire(id);
  return (
    <>
      <ErrorNote message={errorMessage(rep.error)} />
      <EntriesList data={rep.data} />
    </>
  );
}
