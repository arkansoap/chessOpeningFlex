/** Calls about my games: site accounts, sync, PGN files, and the filters shared by every screen. */

import { api } from "./client";
import type { Params } from "./client";
import type { Accounts, Color, Filters, GamesSummary, JobState, PgnUploadResult } from "./types";

/** Query parameters selecting my games: colour plus the active filters. */
export function gameParams(color: Color, filters: Filters): Params {
  const params: Params = { color };
  if (filters.timeClasses.length > 0) params.time_class = filters.timeClasses.join(",");
  if (filters.months > 0) {
    const since = new Date();
    since.setMonth(since.getMonth() - filters.months);
    params.since = since.toISOString().slice(0, 10);
  }
  return params;
}

export const getAccounts = () => api<Accounts>("/accounts");

export const setAccounts = (names: { chesscom: string; lichess: string }) =>
  api<Accounts>("/accounts", { method: "PUT", json: names });

/** `months`: on a first import, how far back to go (0 = everything). */
export const startSync = (months = 0) =>
  api<JobState>("/sync", { method: "POST", json: { months: months || null } });

export const getSyncStatus = () => api<JobState>("/sync/status");

export const stopSync = () => api<JobState>("/sync/stop", { method: "POST" });

export const getSummary = () => api<GamesSummary>("/games/summary");

export const uploadPgn = (pgn: string, player?: string) =>
  api<PgnUploadResult>("/games/upload-pgn", { method: "POST", text: pgn, params: { player } });
