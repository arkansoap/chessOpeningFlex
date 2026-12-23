/** Hooks of the training. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as trainingApi from "../api/training";
import type { Mode, Scope } from "../api/training";
import { questionKeys, repertoireKeys, trainingKeys } from "./keys";

export function useTrainingStats() {
  return useQuery({ queryKey: trainingKeys.stats, queryFn: trainingApi.getStats });
}

/** Moves waiting in the training queue, both colours: the badge of the navigation. */
export function useDueCount(): number {
  const colors = useTrainingStats().data?.colors;
  if (!colors) return 0;
  return colors.white.due + colors.white.new + colors.black.due + colors.black.new;
}

/** What the training is asking for; `n` grows by one at each question drawn. */
export interface Draw {
  n: number;
  scope: Scope;
  mode: Mode;
  /** The entry just asked, not to get it again at once. */
  exclude?: number;
}

/**
 * The position to answer for one draw, with the number of the draw it belongs to.
 *
 * A question is not a resource that goes stale: it is drawn once and stays the same until
 * the page asks for the next one by changing `draw.n`. Hence no automatic refetch
 * (`staleTime: Infinity`, nothing on focus) and nothing kept afterwards (`gcTime: 0`).
 * `keepPreviousData` leaves the previous position on the board while the next one
 * arrives, and the answer to a request that was replaced is dropped by React Query.
 */
export function useQuestion(draw: Draw) {
  return useQuery({
    queryKey: questionKeys.draw(draw.scope, draw.mode, draw.n),
    queryFn: async () => ({
      ...(await trainingApi.getNext(draw.scope, draw.mode, draw.exclude)),
      draw: draw.n,
    }),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

/** An answer moves the review level of the move: the progress and the repertoire follow. */
export function useAnswer() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ entryId, move, reveal, strict }: { entryId: number; move: string; reveal: boolean; strict?: boolean }) =>
      trainingApi.answer(entryId, move, reveal, strict),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: trainingKeys.stats });
      void client.invalidateQueries({ queryKey: repertoireKeys.all });
    },
  });
}
