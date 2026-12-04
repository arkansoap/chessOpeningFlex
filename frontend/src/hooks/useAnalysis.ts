/** Hooks of the engine analysis run on the server, and of the leaks it finds. */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as analysisApi from "../api/analysis";
import type { AnalysisStatus, Color, Filters, JobState } from "../api/types";
import { analysisChanged, analysisKeys } from "./keys";
import { pollWhileRunning, useJobEnd } from "./useJobEnd";

/**
 * How much of my games is analysed, with the analysis job. Asked again while the job
 * runs, so the count of pending positions goes down on screen.
 */
export function useAnalysisStatus() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: analysisKeys.status,
    queryFn: analysisApi.getStatus,
    refetchInterval: (q) => pollWhileRunning(q.state.data?.job),
  });
  useJobEnd(query.data?.job, () => analysisChanged(client));
  return query;
}

/** Starting and stopping answer with the job alone: it replaces the one inside the status. */
function useJobAction(action: () => Promise<JobState>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: (job) =>
      client.setQueryData<AnalysisStatus>(analysisKeys.status, (status) => status && { ...status, job }),
  });
}

export const useRunAnalysis = () => useJobAction(analysisApi.run);
export const useStopAnalysis = () => useJobAction(analysisApi.stop);

/** `keepPreviousData`: the list stays on screen while a new threshold loads. */
export function useLeaks(color: Color, filters: Filters, minLoss: number, minGames: number) {
  return useQuery({
    queryKey: analysisKeys.leaks(color, filters, minLoss, minGames),
    queryFn: () => analysisApi.getLeaks(color, filters, minLoss, minGames),
    placeholderData: keepPreviousData,
  });
}
