import { createContext, Fragment, useContext, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorNote } from "../../components/common";
import { errorMessage } from "../../api/client";
import type { BranchResult, RepertoireSummary, TreeNode } from "../../api/types";
import { useMoveBranch, useTree } from "../../hooks/useRepertoire";
import { useSettings } from "../../hooks/useSettings";
import { explorerLink, numbered, numberedMove } from "../../lib/chess";
import { LEVEL_LABELS, plural } from "../../lib/format";

/** Branches deeper than this start closed. */
const OPEN_DEPTH = 2;

/** The repertoire shown and the others of its colour, where a branch may go. */
const Owner = createContext<{ repertoire: RepertoireSummary; others: RepertoireSummary[] } | null>(null);

/**
 * My repertoire as a tree from the starting position. A run of single moves
 * reads as one line, as in a PGN; the tree only branches where the opponent
 * has several replies. In grey, the replies met in my games that I have no
 * move after yet.
 */
export default function RepertoireTreeView({
  repertoire,
  others,
}: {
  repertoire: RepertoireSummary;
  /** The other repertoires of the colour: each line offers to move or copy itself there. */
  others: RepertoireSummary[];
}) {
  const { filters } = useSettings();
  const tree = useTree(repertoire.id, repertoire.color, filters);

  const toPrepare = useMemo(() => {
    let count = 0;
    const walk = (nodes: TreeNode[]) => {
      for (const node of nodes) {
        if (node.covered === false) count += 1;
        walk(node.children);
      }
    };
    walk(tree.data?.children ?? []);
    return count;
  }, [tree.data]);

  if (tree.error) return <ErrorNote message={errorMessage(tree.error)} />;
  if (!tree.data) return <p className="muted">Chargement…</p>;
  const { children, placed, unreached } = tree.data;
  if (placed === 0 && unreached.length === 0) {
    return (
      <EmptyState title="Le répertoire est vide">
        Va dans l'onglet Outils pour tirer un brouillon de tes parties, ou choisis tes coups un à un
        dans Mes ouvertures avec l'étoile ☆.
      </EmptyState>
    );
  }

  return (
    <Owner.Provider value={{ repertoire, others }}>
    <div className="rtree">
      <p className="muted rtree__legend">
        <strong className="rtree__move rtree__move--mine">Gras</strong> : mes coups ({placed}) ·{" "}
        <span className="rtree__move rtree__move--uncovered">gris</span> : réponses de mes parties sans coup
        prévu ({toPrepare}) · ↪ : position déjà développée ailleurs dans l'arbre
      </p>
      {children.length > 0 ? (
        <Branches nodes={children} depth={0} />
      ) : (
        <p className="muted">Aucun coup choisi depuis la position de départ.</p>
      )}

      {unreached.length > 0 && (
        <details className="group">
          <summary>
            Hors de l'arbre <span className="badge">{unreached.length}</span>
          </summary>
          <p className="muted">
            Des coups choisis après une suite que mon répertoire ne joue pas : on n'y arrive pas
            depuis le départ.
          </p>
          <ul className="entries">
            {unreached.map((entry) => (
              <li key={entry.entry_id} className="entries__row">
                <Link to={explorerLink(entry.line)} className="entries__line">
                  <span className="muted">{numbered(entry.line)}</span>{" "}
                  <strong>{numberedMove(entry.move_san, entry.line.length)}</strong>
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
    </Owner.Provider>
  );
}

/** Sibling moves: each starts a line of its own. */
function Branches({ nodes, depth }: { nodes: TreeNode[]; depth: number }) {
  return (
    <ul className="rtree__branches">
      {nodes.map((node) => (
        <Branch key={node.san} node={node} depth={depth} />
      ))}
    </ul>
  );
}

/** A line of moves, followed while there is a single next move, then its branches. */
function Branch({ node, depth }: { node: TreeNode; depth: number }) {
  const run: TreeNode[] = [node];
  let last = node;
  while (last.children.length === 1) {
    last = last.children[0];
    run.push(last);
  }
  const [moving, setMoving] = useState(false);
  const owner = useContext(Owner);
  // A branch starts before my move, or after the opponent's reply; an uncovered reply
  // holds no move of mine to send anywhere.
  const movable = owner && owner.others.length > 0 && node.covered !== false;
  const line = (
    <span className="rtree__line">
      {run.map((move, i) => (
        <Fragment key={move.ply}>
          {i > 0 && " "}
          <Move node={move} first={i === 0} />
        </Fragment>
      ))}
      {movable && (
        <button
          type="button"
          className="rtree__action"
          title="Déplacer ou copier cette branche vers un autre répertoire"
          aria-expanded={moving}
          onClick={(e) => {
            e.preventDefault();
            setMoving((m) => !m);
          }}
        >
          ⇄
        </button>
      )}
    </span>
  );
  const mover =
    moving && owner ? (
      <BranchMover
        from={owner.repertoire}
        others={owner.others}
        line={node.mine ? node.line.slice(0, -1) : node.line}
        label={numberedMove(node.san, node.ply)}
        onDone={() => setMoving(false)}
      />
    ) : null;
  if (last.children.length === 0)
    return (
      <li className="rtree__leaf">
        {line}
        {mover}
      </li>
    );
  return (
    <li>
      <details open={depth < OPEN_DEPTH}>
        <summary>
          {line} <span className="muted rtree__count">{last.children.length} réponses</span>
        </summary>
        {mover}
        <Branches nodes={last.children} depth={depth + 1} />
      </details>
    </li>
  );
}

function Move({ node, first }: { node: TreeNode; first: boolean }) {
  // The number before each White move, and before a Black move opening a line.
  const label = node.ply % 2 === 0 || first ? numberedMove(node.san, node.ply) : node.san;
  const kind = node.mine ? "mine" : node.covered === false ? "uncovered" : "theirs";
  const title = [
    node.games > 0 ? plural(node.games, "partie") : "jamais joué en partie",
    node.mine && node.srs_level !== undefined ? `révision : ${LEVEL_LABELS[Math.min(node.srs_level, 8)]}` : null,
    node.covered === false ? "pas encore de coup prévu après" : null,
    node.comment ?? null,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <Link to={explorerLink(node.line)} className={`rtree__move rtree__move--${kind}`} title={title}>
      {label}
      {node.covered === false && node.games > 0 && <span className="rtree__games"> ({node.games})</span>}
      {node.comment && <span aria-label="note"> ✎</span>}
      {node.transposition && <span title="Position développée ailleurs dans l'arbre"> ↪</span>}
    </Link>
  );
}

/** Sends the branch starting at a position to another repertoire of the colour. */
function BranchMover({
  from,
  others,
  line,
  label,
  onDone,
}: {
  from: RepertoireSummary;
  others: RepertoireSummary[];
  /** Moves leading to the position the branch starts at. */
  line: string[];
  /** The first move of the branch, as shown. */
  label: string;
  onDone: () => void;
}) {
  const [target, setTarget] = useState(others[0]?.id ?? 0);
  const [mode, setMode] = useState<"move" | "copy">("copy");
  const [result, setResult] = useState<BranchResult | null>(null);
  const move = useMoveBranch();
  const targetName = others.find((o) => o.id === target)?.name ?? "";

  if (result) {
    return (
      <div className="note rtree__mover" role="status">
        <p>
          {plural(result.moved, mode === "copy" ? "coup copié" : "coup déplacé", mode === "copy" ? "coups copiés" : "coups déplacés")}{" "}
          vers « {targetName} »
          {result.merged > 0 && `, ${plural(result.merged, "déjà présent", "déjà présents")}`}.
        </p>
        {result.filled.added.length > 0 && (
          <p>
            Ajoutés aussi pour y mener : {result.filled.added.map((m) => numberedMove(m.san, m.ply)).join(", ")}.
          </p>
        )}
        {result.conflicts.map((c) => (
          <p key={c.line.join(" ")}>
            Laissé dans « {from.name} » : {numberedMove(c.san, c.ply)}, car « {targetName} » joue{" "}
            {numberedMove(c.repertoire_move, c.ply)}.
          </p>
        ))}
        {result.filled.conflicts.map((c) => (
          <p key={`f${c.ply}`}>
            En {numberedMove(c.san, c.ply)}, « {targetName} » joue {numberedMove(c.repertoire_move, c.ply)} : la
            branche n'y est pas atteinte depuis le départ.
          </p>
        ))}
        <button type="button" className="btn btn--small" onClick={onDone}>
          Fermer
        </button>
      </div>
    );
  }

  return (
    <div className="card rtree__mover">
      <p>
        La branche à partir de <strong>{label}</strong> :
      </p>
      <div className="filters">
        <div className="segmented" role="group" aria-label="Déplacer ou copier">
          {(["copy", "move"] as const).map((m) => (
            <button
              key={m}
              type="button"
              className={`segmented__item${mode === m ? " segmented__item--active" : ""}`}
              aria-pressed={mode === m}
              onClick={() => setMode(m)}
            >
              {m === "copy" ? "Copier" : "Déplacer"}
            </button>
          ))}
        </div>
        <label className="filters__period">
          vers
          <select value={target} onChange={(e) => setTarget(Number(e.target.value))}>
            {others.map((o) => (
              <option key={o.id} value={o.id}>
                {o.name}
              </option>
            ))}
          </select>
        </label>
      </div>
      <ErrorNote message={errorMessage(move.error)} />
      <div className="actions">
        <button
          type="button"
          className="btn btn--primary"
          disabled={move.isPending || !target}
          onClick={() =>
            move.mutate(
              { repertoireId: from.id, line, target, mode },
              { onSuccess: (data) => setResult(data) },
            )
          }
        >
          {mode === "copy" ? "Copier la branche" : "Déplacer la branche"}
        </button>
        <button type="button" className="btn btn--ghost" onClick={onDone}>
          Annuler
        </button>
      </div>
    </div>
  );
}
