import type { BranchResult } from "../api/types";
import { numberedMove } from "../lib/chess";
import { plural } from "../lib/format";

/** What moving or copying a branch to another repertoire did. */
export default function BranchReport({
  result,
  mode,
  from,
  target,
}: {
  result: BranchResult;
  mode: "move" | "copy";
  /** Names of the two repertoires. */
  from: string;
  target: string;
}) {
  return (
    <>
      <p>
        {plural(result.moved, mode === "copy" ? "coup copié" : "coup déplacé", mode === "copy" ? "coups copiés" : "coups déplacés")}{" "}
        vers « {target} »
        {result.merged > 0 && `, ${plural(result.merged, "déjà présent", "déjà présents")}`}.
      </p>
      {result.filled.added.length > 0 && (
        <p>Ajoutés aussi pour y mener : {result.filled.added.map((m) => numberedMove(m.san, m.ply)).join(", ")}.</p>
      )}
      {result.conflicts.map((c) => (
        <p key={c.line.join(" ")}>
          Laissé dans « {from} » : {numberedMove(c.san, c.ply)}, car « {target} » joue{" "}
          {numberedMove(c.repertoire_move, c.ply)}.
        </p>
      ))}
      {result.filled.conflicts.map((c) => (
        <p key={`f${c.ply}`}>
          En {numberedMove(c.san, c.ply)}, « {target} » joue {numberedMove(c.repertoire_move, c.ply)} : la branche
          n'y est pas atteinte depuis le départ.
        </p>
      ))}
    </>
  );
}
