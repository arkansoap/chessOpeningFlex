/**
 * Hooks of my repertoires. Every write ends with `repertoireChanged`, which refreshes
 * what is derived from the repertoires on all screens (hooks/keys.ts).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as repertoireApi from "../api/repertoire";
import type { DraftOptions } from "../api/repertoire";
import type { Color, Filters, RepertoireSummary } from "../api/types";
import { repertoireChanged, repertoireKeys } from "./keys";
import { useSettings } from "./useSettings";

/** All my repertoires, white first, each colour in its order. */
export function useRepertoires() {
  return useQuery({ queryKey: repertoireKeys.list, queryFn: repertoireApi.listRepertoires });
}

export interface ActiveRepertoire {
  /** The repertoires of the colour, in their order. */
  list: RepertoireSummary[];
  /** The one written to: the remembered choice, else the first one. */
  active: RepertoireSummary | undefined;
  setActive: (id: number) => void;
  /** More than one repertoire for this colour: the screens show the selectors. */
  several: boolean;
}

/** The repertoires of a colour and the active one, remembered on the device. */
export function useActiveRepertoire(color: Color): ActiveRepertoire {
  const { activeRepertoires, setActiveRepertoire } = useSettings();
  const all = useRepertoires().data;
  const list = (all ?? []).filter((rep) => rep.color === color);
  const active = list.find((rep) => rep.id === activeRepertoires[color]) ?? list[0];
  return {
    list,
    active,
    setActive: (id: number) => setActiveRepertoire(color, id),
    several: list.length > 1,
  };
}

export function useRepertoire(id: number | undefined) {
  return useQuery({
    queryKey: repertoireKeys.one(id ?? 0),
    queryFn: () => repertoireApi.getRepertoire(id as number),
    enabled: id !== undefined,
  });
}

export function useCoverage(color: Color, filters: Filters, repertoireId?: number) {
  return useQuery({
    queryKey: repertoireKeys.coverage(color, filters, repertoireId),
    queryFn: () => repertoireApi.getCoverage(color, filters, repertoireId),
  });
}

export function useTree(id: number | undefined, color: Color, filters: Filters) {
  return useQuery({
    queryKey: repertoireKeys.tree(id ?? 0, filters),
    queryFn: () => repertoireApi.getTree(id as number, color, filters),
    enabled: id !== undefined,
  });
}

export function useReview(color: Color, limit: number, repertoireId?: number) {
  return useQuery({
    queryKey: repertoireKeys.review(color, limit, repertoireId),
    queryFn: () => repertoireApi.getReview(color, limit, repertoireId),
  });
}

/** Choose the move I play in the position reached by `line`, in one repertoire. */
export function useSetMove() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (choice: { repertoireId: number; line: string[]; move: string; source?: string }) =>
      repertoireApi.setMove(choice.repertoireId, choice.line, choice.move, choice.source),
    onSuccess: () => repertoireChanged(client),
  });
}

export function useSetComment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ entryId, comment }: { entryId: number; comment: string }) =>
      repertoireApi.setComment(entryId, comment),
    onSuccess: () => repertoireChanged(client),
  });
}

export function useRemoveEntry() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: repertoireApi.removeEntry,
    onSuccess: () => repertoireChanged(client),
  });
}

/** A proposal (`dry_run`) changes nothing; applying it does. */
export function useDraft() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      repertoireId,
      color,
      filters,
      options,
    }: {
      repertoireId: number;
      color: Color;
      filters: Filters;
      options: DraftOptions;
    }) => repertoireApi.draft(repertoireId, color, filters, options),
    onSuccess: (_draft, { options }) => {
      if (!options.dry_run) repertoireChanged(client);
    },
  });
}

export function useImportPgn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ repertoireId, pgn, overwrite }: { repertoireId: number; pgn: string; overwrite: boolean }) =>
      repertoireApi.importPgn(repertoireId, pgn, overwrite),
    onSuccess: () => repertoireChanged(client),
  });
}

export function useCreateRepertoire() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ name, color }: { name: string; color: Color }) => repertoireApi.createRepertoire(name, color),
    onSuccess: () => repertoireChanged(client),
  });
}

export function useRenameRepertoire() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => repertoireApi.renameRepertoire(id, name),
    onSuccess: () => repertoireChanged(client),
  });
}

export function useDeleteRepertoire() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: repertoireApi.deleteRepertoire,
    onSuccess: () => repertoireChanged(client),
  });
}

export function useMoveBranch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (args: { repertoireId: number; line: string[]; target: number; mode: "move" | "copy" }) =>
      repertoireApi.moveBranch(args.repertoireId, args.line, args.target, args.mode),
    onSuccess: () => repertoireChanged(client),
  });
}
