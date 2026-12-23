import { useState } from "react";
import { errorMessage } from "../../api/client";
import type { PositionView, RepertoireEntry } from "../../api/types";
import RepertoirePicker from "../../components/RepertoirePicker";
import { useActiveRepertoire, useRemoveEntry, useSetComment } from "../../hooks/useRepertoire";
import { numberedMove } from "../../lib/chess";

interface BoxProps {
  position: PositionView;
  /** Make the move that led to this position my repertoire move. */
  onAdoptLast: () => void;
}

/**
 * My repertoire move in the current position, with its note. With several repertoires
 * for the colour: the one written to, and what the others play here.
 */
export default function RepertoireBox(props: BoxProps) {
  const { position } = props;
  const { several } = useActiveRepertoire(position.color);
  const others = position.other_repertoires.filter((o) => o.move_san !== position.repertoire?.move_san);
  if (!several) return <MyMove {...props} />;
  return (
    <div className="rep-group">
      <RepertoirePicker color={position.color} />
      <MyMove {...props} />
      {others.length > 0 && (
        <p className="muted rep-box__others">
          {others.map((o) => `Dans « ${o.name} » : ${numberedMove(o.move_san, position.line.length)}`).join(" · ")}
        </p>
      )}
    </div>
  );
}

function MyMove({ position, onAdoptLast }: BoxProps) {
  const entry = position.repertoire;
  const removeEntry = useRemoveEntry();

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
    return (
      <div className="rep-box rep-box--empty rep-box--action">
        <span>
          {last.repertoire_move
            ? `Mon coup de répertoire ici est ${last.repertoire_move}.`
            : "Pas encore de coup de répertoire avant ce coup."}
        </span>
        <button type="button" className="btn btn--small" onClick={onAdoptLast}>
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
