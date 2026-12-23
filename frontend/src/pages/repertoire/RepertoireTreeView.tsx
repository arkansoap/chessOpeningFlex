import { Fragment, useMemo } from "react";
import { Link } from "react-router-dom";
import { EmptyState, ErrorNote } from "../../components/common";
import { errorMessage } from "../../api/client";
import type { TreeNode } from "../../api/types";
import { useTree } from "../../hooks/useRepertoire";
import { useSettings } from "../../hooks/useSettings";
import { explorerLink, numbered, numberedMove } from "../../lib/chess";
import { LEVEL_LABELS, plural } from "../../lib/format";

/** Branches deeper than this start closed. */
const OPEN_DEPTH = 2;

/**
 * My repertoire as a tree from the starting position. A run of single moves
 * reads as one line, as in a PGN; the tree only branches where the opponent
 * has several replies. In grey, the replies met in my games that I have no
 * move after yet.
 */
export default function RepertoireTreeView() {
  const { color, filters } = useSettings();
  const tree = useTree(color, filters);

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
  const line = (
    <span className="rtree__line">
      {run.map((move, i) => (
        <Fragment key={move.ply}>
          {i > 0 && " "}
          <Move node={move} first={i === 0} />
        </Fragment>
      ))}
    </span>
  );
  if (last.children.length === 0) return <li className="rtree__leaf">{line}</li>;
  return (
    <li>
      <details open={depth < OPEN_DEPTH}>
        <summary>
          {line} <span className="muted rtree__count">{last.children.length} réponses</span>
        </summary>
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
