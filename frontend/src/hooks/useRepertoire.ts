/**
 * Hooks of the repertoire. Every write ends with `repertoireChanged`, which refreshes
 * what is derived from the repertoire on all screens (hooks/keys.ts).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as repertoireApi from "../api/repertoire";
import type { DraftOptions } from "../api/repertoire";
import type { Color, Filters } from "../api/types";
import { repertoireChanged, repertoireKeys } from "./keys";

export function useRepertoire(color: Color) {
  return useQuery({
    queryKey: repertoireKeys.one(color),
    queryFn: () => repertoireApi.getRepertoire(color),
  });
}

export function useCoverage(color: Color, filters: Filters) {
  return useQuery({
    queryKey: repertoireKeys.coverage(color, filters),
    queryFn: () => repertoireApi.getCoverage(color, filters),
  });
}

export function useTree(color: Color, filters: Filters) {
  return useQuery({
    queryKey: repertoireKeys.tree(color, filters),
    queryFn: () => repertoireApi.getTree(color, filters),
  });
}

export function useReview(color: Color, limit: number) {
  return useQuery({
    queryKey: repertoireKeys.review(color, limit),
    queryFn: () => repertoireApi.getReview(color, limit),
  });
}

/** Choose the move I play in the position reached by `line`. */
export function useSetMove() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (choice: { color: Color; line: string[]; move: string; source?: string }) =>
      repertoireApi.setMove(choice.color, choice.line, choice.move, choice.source),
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
    mutationFn: ({ color, filters, options }: { color: Color; filters: Filters; options: DraftOptions }) =>
      repertoireApi.draft(color, filters, options),
    onSuccess: (_draft, { options }) => {
      if (!options.dry_run) repertoireChanged(client);
    },
  });
}

export function useImportPgn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ color, pgn, overwrite }: { color: Color; pgn: string; overwrite: boolean }) =>
      repertoireApi.importPgn(color, pgn, overwrite),
    onSuccess: () => repertoireChanged(client),
  });
}
