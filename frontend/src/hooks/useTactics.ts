/** Hooks of the scan of my games for missed tactics, and of what it found. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import * as tacticsApi from "../api/tactics";
import type { ExerciseFilters, JobState, MissedFilters, TacticsStatus } from "../api/types";
import { tacticsKeys } from "./keys";
import { pollWhileRunning, useJobEnd } from "./useJobEnd";

/**
 * How much of my games is scanned, with the scan job. Asked again while the job runs; the
 * list of missed tactics is refreshed whenever the count grows, so it fills up on screen.
 */
export function useTacticsStatus() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: tacticsKeys.status,
    queryFn: tacticsApi.getStatus,
    refetchInterval: (q) => pollWhileRunning(q.state.data?.job),
  });
  const missed = query.data?.missed;
  useEffect(() => {
    if (missed !== undefined) void client.invalidateQueries({ queryKey: tacticsKeys.missedAll });
  }, [client, missed]);
  useJobEnd(query.data?.job, () => void client.invalidateQueries({ queryKey: tacticsKeys.all }));
  return query;
}

/** Starting and stopping answer with the job alone: it replaces the one inside the status. */
function useJobAction(action: () => Promise<JobState>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: (job) =>
      client.setQueryData<TacticsStatus>(tacticsKeys.status, (status) => status && { ...status, job }),
  });
}

export const useRunScan = () => useJobAction(tacticsApi.runScan);
export const useStopScan = () => useJobAction(tacticsApi.stopScan);

/** `keepPreviousData`: the list stays on screen while a filter or a longer page loads. */
export function useMissed(filters: MissedFilters, limit: number) {
  return useQuery({
    queryKey: tacticsKeys.missed(filters, limit),
    queryFn: () => tacticsApi.getMissed(filters, limit),
    placeholderData: keepPreviousData,
  });
}

/** What the series is asking for; `n` grows by one at each exercise drawn. */
export interface ExerciseDraw {
  n: number;
  filters: ExerciseFilters;
  /** The exercise just done, not to get it again at once. */
  exclude?: number;
}

/**
 * The exercise of one draw, with the number of the draw. Drawn once, never refetched
 * behind my back (same reasons as the opening training, see useQuestion).
 */
export function useExercise(draw: ExerciseDraw) {
  return useQuery({
    queryKey: tacticsKeys.exercise(draw.filters, draw.n),
    queryFn: async () => ({ ...(await tacticsApi.getNextExercise(draw.filters, draw.exclude)), draw: draw.n }),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
}

export function useRecordAttempt() {
  return useMutation({
    mutationFn: ({ id, success, slower }: { id: number; success: boolean; slower?: boolean }) =>
      tacticsApi.recordAttempt(id, success, slower),
  });
}
