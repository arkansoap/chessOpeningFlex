import { useState } from "react";
import { ErrorNote } from "../../components/common";
import { errorMessage } from "../../api/client";
import type { Color, RepertoireSummary } from "../../api/types";
import {
  useActiveRepertoire,
  useCreateRepertoire,
  useDeleteRepertoire,
  useRenameRepertoire,
} from "../../hooks/useRepertoire";
import { plural } from "../../lib/format";

/** Create, rename and delete the repertoires of a colour. */
export default function ManageRepertoires({ color, onClose }: { color: Color; onClose: () => void }) {
  const { list, setActive } = useActiveRepertoire(color);
  const create = useCreateRepertoire();
  const [name, setName] = useState("");

  const add = () =>
    create.mutate(
      { name, color },
      {
        onSuccess: (made) => {
          setName("");
          setActive(made.id);
        },
      },
    );

  return (
    <section className="card manage">
      <div className="manage__head">
        <h2>Mes répertoires {color === "white" ? "Blancs" : "Noirs"}</h2>
        <button type="button" className="btn btn--ghost btn--small" onClick={onClose}>
          Fermer
        </button>
      </div>
      <ul className="entries">
        {list.map((rep) => (
          <RepertoireRow key={rep.id} rep={rep} last={list.length === 1} />
        ))}
      </ul>
      <form
        className="manage__new"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) add();
        }}
      >
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nouveau répertoire, ex. Anti-Sicilienne"
          maxLength={100}
          aria-label="Nom du nouveau répertoire"
        />
        <button type="submit" className="btn btn--primary" disabled={create.isPending || !name.trim()}>
          Créer
        </button>
      </form>
      <ErrorNote message={errorMessage(create.error)} />
      <p className="muted">
        Un nouveau répertoire part vide : choisis ses coups dans Mes ouvertures, ou copie une branche
        depuis l'arbre d'un autre répertoire (bouton ⇄).
      </p>
    </section>
  );
}

function RepertoireRow({ rep, last }: { rep: RepertoireSummary; last: boolean }) {
  const [name, setName] = useState(rep.name);
  const rename = useRenameRepertoire();
  const remove = useDeleteRepertoire();
  const changed = name.trim() !== rep.name && name.trim() !== "";

  const confirmDelete = () => {
    const what = rep.entries > 0 ? ` et ses ${plural(rep.entries, "coup")} (avec leur historique de révision)` : "";
    if (window.confirm(`Supprimer « ${rep.name} »${what} ?`)) remove.mutate(rep.id);
  };

  return (
    <li className="entries__row manage__row">
      <form
        className="manage__rename"
        onSubmit={(e) => {
          e.preventDefault();
          if (changed) rename.mutate({ id: rep.id, name });
        }}
      >
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={100} aria-label="Nom" />
        {changed && (
          <button type="submit" className="btn btn--small" disabled={rename.isPending}>
            Renommer
          </button>
        )}
      </form>
      <span className="muted">{plural(rep.entries, "coup")}</span>
      <button
        type="button"
        className="btn btn--ghost btn--small"
        disabled={last || remove.isPending}
        title={last ? "Seul répertoire de cette couleur : il ne peut pas être supprimé" : "Supprimer"}
        onClick={confirmDelete}
      >
        Supprimer
      </button>
      <ErrorNote message={errorMessage(rename.error ?? remove.error)} />
    </li>
  );
}
