/** Hooks about my games: site accounts, the sync job, PGN files. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import * as gamesApi from "../api/games";
import { gameKeys, gamesChanged } from "./keys";
import { pollWhileRunning, useJobEnd } from "./useJobEnd";

export function useAccounts() {
  return useQuery({ queryKey: gameKeys.accounts, queryFn: gamesApi.getAccounts });
}

export function useSummary() {
  return useQuery({ queryKey: gameKeys.summary, queryFn: gamesApi.getSummary });
}

export function useSaveAccounts() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: gamesApi.setAccounts,
    onSuccess: (accounts) => client.setQueryData(gameKeys.accounts, accounts),
  });
}

/**
 * The sync runs on the server; this follows it. While it runs its state is asked again
 * every second or so, and when it ends everything computed from my games is refreshed.
 */
export function useSyncJob() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: gameKeys.sync,
    queryFn: gamesApi.getSyncStatus,
    refetchInterval: (q) => pollWhileRunning(q.state.data),
  });
  useJobEnd(query.data, () => gamesChanged(client));
  return { job: query.data ?? null, running: query.data?.status === "running" };
}

/** Starting and stopping answer with the new state of the job: it goes straight to the cache. */
export function useStartSync() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (months: number) => gamesApi.startSync(months),
    onSuccess: (job) => client.setQueryData(gameKeys.sync, job),
  });
}

export function useStopSync() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: gamesApi.stopSync,
    onSuccess: (job) => client.setQueryData(gameKeys.sync, job),
  });
}

export function useUploadPgn() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ pgn, player }: { pgn: string; player?: string }) => gamesApi.uploadPgn(pgn, player),
    onSuccess: () => gamesChanged(client),
  });
}
