/** Hooks of the opening tree. */

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import * as explorerApi from "../api/explorer";
import type { Color, Filters } from "../api/types";
import { explorerKeys, lichessKeys } from "./keys";

/**
 * Everything known about the position reached by `line`.
 *
 * `keepPreviousData`: while the next position loads, the previous one stays available
 * (`isPlaceholderData` is then true), so the panel does not collapse at every move.
 * React Query passes a `signal` that cancels the request when the position changes
 * before the answer arrives.
 */
export function usePosition(color: Color, filters: Filters, line: string[], repertoireId?: number) {
  return useQuery({
    queryKey: explorerKeys.position(color, filters, line.join(" "), repertoireId),
    queryFn: ({ signal }) => explorerApi.getPosition(color, filters, line, repertoireId, signal),
    placeholderData: keepPreviousData,
  });
}

export function useOpenings(color: Color, filters: Filters) {
  return useQuery({
    queryKey: explorerKeys.openings(color, filters),
    queryFn: () => explorerApi.getOpenings(color, filters),
  });
}

/** Lichess statistics barely move from one hour to the next: kept for the session. */
export function useLichess(line: string[], rating: number) {
  return useQuery({
    queryKey: lichessKeys.stats(line.join(" "), rating),
    queryFn: () => explorerApi.getLichess(line, rating),
    staleTime: 60 * 60 * 1000,
  });
}
