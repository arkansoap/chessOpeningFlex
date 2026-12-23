import type { Color } from "../api/types";
import { useActiveRepertoire } from "../hooks/useRepertoire";

/**
 * The active repertoire of a colour, as a select. Nothing when the colour has a single
 * repertoire: the screens then look as they did before there were several.
 */
export default function RepertoirePicker({ color, label = "Répertoire" }: { color: Color; label?: string }) {
  const { list, active, setActive, several } = useActiveRepertoire(color);
  if (!several || !active) return null;
  return (
    <label className="filters__period rep-picker">
      {label}
      <select value={active.id} onChange={(e) => setActive(Number(e.target.value))}>
        {list.map((rep) => (
          <option key={rep.id} value={rep.id}>
            {rep.name}
          </option>
        ))}
      </select>
    </label>
  );
}
