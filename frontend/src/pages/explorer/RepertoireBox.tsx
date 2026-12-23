import { useState } from "react";
import { errorMessage } from "../../api/client";
import type { BranchResult, PositionView, RepertoireEntry, RepertoireSummary } from "../../api/types";
import BranchReport from "../../components/BranchReport";
import { ErrorNote } from "../../components/common";
import RepertoirePicker from "../../components/RepertoirePicker";
import {
  useActiveRepertoire,
  useCreateRepertoire,
  useMoveBranch,
  useRemoveEntry,
  useSetComment,
} from "../../hooks/useRepertoire";
import { numberedMove } from "../../lib/chess";
import { plural } from "../../lib/format";

interface BoxProps {
  position: PositionView;
  /** Make the move that led to this position my repertoire move. */
  onAdoptLast: () => void;
}

interface Moved {
  /** The position it was done from: the report shows there only. */
  at: string;
  result: BranchResult;
  from: string;
  target: string;
}

/**
 * My repertoire move in the current position, with its note. With several repertoires
 * for the colour: the one written to, and what the others play here.
 */
export default function RepertoireBox(props: BoxProps) {
  const { position } = props;
  const { several, list } = useActiveRepertoire(position.color);
  const [moved, setMoved] = useState<Moved | null>(null);
  const here = position.line.join(" ");
  const others = position.other_repertoires.filter((o) => o.move_san !== position.repertoire?.move_san);
  // One wrapper whatever the number of repertoires: creating one while replacing a move
  // must not remount what is on screen.
  return (
    <div className="rep-group">
      {several && <RepertoirePicker color={position.color} />}
      <MyMove
        key={here}
        {...props}
        repertoires={list}
        onMoved={(result, target) => setMoved({ at: here, result, from: position.repertoire_name, target })}
      />
      {others.length > 0 && (
        <p className="muted rep-box__others">
          {others.map((o) => `Dans « ${o.name} » : ${numberedMove(o.move_san, position.line.length)}`).join(" · ")}
        </p>
      )}
      {moved?.at === here && (
        <div className="note rep-replace" role="status">
          <p>
            <strong>Ancienne ligne</strong>
          </p>
          <BranchReport result={moved.result} mode="move" from={moved.from} target={moved.target} />
          <button type="button" className="btn btn--small" onClick={() => setMoved(null)}>
            Fermer
          </button>
        </div>
      )}
    </div>
  );
}

interface MyMoveProps extends BoxProps {
  /** The repertoires of the colour. */
  repertoires: RepertoireSummary[];
  onMoved: (result: BranchResult, target: string) => void;
}

function MyMove({ position, onAdoptLast, repertoires, onMoved }: MyMoveProps) {
  const entry = position.repertoire;
  const removeEntry = useRemoveEntry();
  const [replacing, setReplacing] = useState(false);

  if (!position.my_turn) {
    // After a move of mine: offer to make it my repertoire move. This is how
    // a move I have never played in a game enters the repertoire.
    const last = position.last_move;
    if (!last) return null;
    const label = numberedMove(last.san, position.line.length - 1);
    if (last.is_repertoire) {
      return (
        <div className="rep-box">
          <span>
            ★ <strong>{label}</strong> est mon coup de répertoire.
          </span>
        </div>
      );
    }
    // Replacing a move that has a follow-up: first offer to move that line away.
    const hasLine = last.repertoire_move !== null && last.repertoire_branch > 1;
    if (replacing && hasLine)
      return (
        <ReplaceChoice
          position={position}
          repertoires={repertoires}
          onAdoptLast={onAdoptLast}
          onMoved={onMoved}
          onCancel={() => setReplacing(false)}
        />
      );
    return (
      <div className="rep-box rep-box--empty rep-box--action">
        <span>
          {last.repertoire_move
            ? `Mon coup de répertoire ici est ${last.repertoire_move}.`
            : "Pas encore de coup de répertoire avant ce coup."}
        </span>
        <button type="button" className="btn btn--small" onClick={hasLine ? () => setReplacing(true) : onAdoptLast}>
          ☆ {last.repertoire_move ? `Le remplacer par ${label}` : `Choisir ${label}`}
        </button>
      </div>
    );
  }
  if (!entry) {
    return (
      <div className="rep-box rep-box--empty">
        Pas encore de coup de répertoire ici : touche ☆ à côté d'un coup pour le choisir.
      </div>
    );
  }

  const chosen = position.moves.find((m) => m.is_repertoire);

  return (
    <div className="rep-box">
      <div className="rep-box__head">
        <span>
          ★ Mon coup : <strong>{numberedMove(entry.move_san, position.line.length)}</strong>
        </span>
        <button
          type="button"
          className="btn btn--ghost btn--small"
          disabled={removeEntry.isPending}
          onClick={() => removeEntry.mutate(entry.id)}
        >
          Retirer
        </button>
      </div>
      {chosen?.severity && (
        <p className="rep-box__warning">
          Le moteur le juge comme une {chosen.severity}
          {position.eval?.best_san ? ` : il préfère ${position.eval.best_san}.` : "."}
        </p>
      )}
      {/* `key`: a new field, with the saved text, for each move and each saved version. */}
      <NoteField key={`${entry.id}:${entry.comment ?? ""}`} entry={entry} />
      {removeEntry.error && <p className="error">{errorMessage(removeEntry.error)}</p>}
    </div>
  );
}

/** The note of a repertoire move, saved when the field loses focus. */
function NoteField({ entry }: { entry: RepertoireEntry }) {
  const [note, setNote] = useState(entry.comment ?? "");
  const setComment = useSetComment();

  const save = () => {
    if (note !== (entry.comment ?? "")) setComment.mutate({ entryId: entry.id, comment: note });
  };

  return (
    <>
      <textarea
        className="rep-box__note"
        rows={2}
        placeholder="Note : l'idée, le plan, le piège à connaître…"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        onBlur={save}
      />
      {setComment.error && <p className="error">{errorMessage(setComment.error)}</p>}
    </>
  );
}

/**
 * Before replacing my move by the one just played: move the old move and what follows it
 * to another repertoire (an existing one or a new one), or replace it anyway.
 */
function ReplaceChoice({
  position,
  repertoires,
  onAdoptLast,
  onMoved,
  onCancel,
}: {
  position: PositionView;
  repertoires: RepertoireSummary[];
  onAdoptLast: () => void;
  onMoved: (result: BranchResult, target: string) => void;
  onCancel: () => void;
}) {
  const last = position.last_move!;
  const oldMove = last.repertoire_move ?? "";
  const ply = position.line.length - 1;
  const oldLabel = numberedMove(oldMove, ply);
  const newLabel = numberedMove(last.san, ply);
  const there = new Map(last.elsewhere.map((e) => [e.id, e.move_san]));
  const targets = repertoires.filter((r) => r.id !== position.repertoire_id);
  // A repertoire that plays another move here would hold the line without reaching it.
  const blocked = (r: RepertoireSummary) => {
    const move = there.get(r.id);
    return move !== undefined && move !== oldMove;
  };
  const [target, setTarget] = useState<number | "new">(targets.find((r) => !blocked(r))?.id ?? "new");
  const [name, setName] = useState("");
  const [error, setError] = useState<unknown>(null);
  const create = useCreateRepertoire();
  const move = useMoveBranch();
  const busy = create.isPending || move.isPending;

  const moveThenReplace = async () => {
    setError(null);
    try {
      const dest =
        target === "new"
          ? await create.mutateAsync({ name: name.trim(), color: position.color })
          : targets.find((r) => r.id === target);
      if (!dest) return;
      const result = await move.mutateAsync({
        repertoireId: position.repertoire_id,
        line: position.line.slice(0, -1),
        target: dest.id,
        mode: "move",
      });
      onMoved(result, dest.name);
      onAdoptLast();
    } catch (e) {
      setError(e);
    }
  };

  return (
    <div className="card rep-replace">
      <p>
        <strong>{oldLabel}</strong> est ton coup ici dans « {position.repertoire_name} », suivi de{" "}
        {plural(last.repertoire_branch - 1, "autre coup", "autres coups")} de ta ligne. Avant de jouer{" "}
        <strong>{newLabel}</strong> à la place :
      </p>
      <label className="inline-field rep-replace__target">
        Déplacer cette ligne vers
        <select
          value={target}
          onChange={(e) => setTarget(e.target.value === "new" ? "new" : Number(e.target.value))}
        >
          {targets.map((r) => (
            <option key={r.id} value={r.id} disabled={blocked(r)}>
              {r.name}
              {blocked(r) && ` (y joue ${numberedMove(there.get(r.id) ?? "", ply)})`}
            </option>
          ))}
          <option value="new">Nouveau répertoire…</option>
        </select>
      </label>
      {target === "new" && (
        <input
          className="rep-replace__name"
          placeholder="Nom du nouveau répertoire"
          aria-label="Nom du nouveau répertoire"
          value={name}
          maxLength={100}
          onChange={(e) => setName(e.target.value)}
        />
      )}
      <ErrorNote message={errorMessage(error)} />
      <div className="actions">
        <button
          type="button"
          className="btn btn--primary"
          disabled={busy || (target === "new" && !name.trim())}
          onClick={moveThenReplace}
        >
          Déplacer puis jouer {newLabel}
        </button>
        <button
          type="button"
          className="btn"
          disabled={busy}
          onClick={() => {
            onAdoptLast();
            onCancel();
          }}
        >
          Remplacer sans déplacer
        </button>
        <button type="button" className="btn btn--ghost" disabled={busy} onClick={onCancel}>
          Annuler
        </button>
      </div>
      <p className="muted rep-replace__hint">
        Sans déplacer, la suite de {oldLabel} reste dans « {position.repertoire_name} », hors de l'arbre.
      </p>
    </div>
  );
}
