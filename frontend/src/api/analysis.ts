/** Calls of the engine analysis run on the server, and of the leaks it finds. */

import { api } from "./client";
import { gameParams } from "./games";
import type { AnalysisStatus, Color, Filters, JobState, Leak } from "./types";

export const getStatus = () => api<AnalysisStatus>("/analysis/status");

export const run = () => api<JobState>("/analysis/run", { method: "POST", json: {} });

export const stop = () => api<JobState>("/analysis/stop", { method: "POST" });

export const getLeaks = (color: Color, filters: Filters, minLoss: number, minGames: number) =>
  api<{ total: number; leaks: Leak[] }>("/leaks", {
    params: { ...gameParams(color, filters), min_loss: minLoss, min_games: minGames },
  });
