/** Calls of the scan of my games for missed tactics. */

import { api } from "./client";
import type { JobState, MissedFilters, MissedPage, TacticsStatus } from "./types";

export const getStatus = () => api<TacticsStatus>("/tactics/status");

export const runScan = () => api<JobState>("/tactics/scan", { method: "POST" });

export const stopScan = () => api<JobState>("/tactics/scan/stop", { method: "POST" });

export const getMissed = (filters: MissedFilters, limit: number) =>
  api<MissedPage>("/tactics/missed", {
    params: {
      color: filters.color,
      time_class: filters.timeClass,
      sort: filters.sort,
      exercise: filters.exercise && filters.exercise === "yes",
      limit,
    },
  });
