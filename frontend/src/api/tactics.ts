/** Calls of the scan of my games for missed tactics. */

import { api } from "./client";
import type {
  AttemptResult,
  Exercise,
  ExerciseFilters,
  JobState,
  MissedFilters,
  MissedPage,
  NextExercise,
  TacticsStatus,
} from "./types";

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

export const getNextExercise = async (filters: ExerciseFilters, exclude?: number): Promise<NextExercise> => {
  const data = await api<{ remaining: number; counts: NextExercise["counts"]; puzzle: Exercise | null }>(
    "/tactics/puzzles/next",
    { params: { theme: filters.theme, time_class: filters.timeClass, mode: filters.mode, exclude } },
  );
  return { remaining: data.remaining, counts: data.counts, exercise: data.puzzle };
};

/** `slower`: solved by a mate longer than the solution's. */
export const recordAttempt = (id: number, success: boolean, slower = false) =>
  api<AttemptResult>(`/tactics/puzzles/${id}/attempt`, { method: "POST", json: { success, slower } });

/** One position evaluated by the server's engine; the score is from White's side. */
export const evaluateOnServer = (fen: string, depth: number) =>
  api<{ cp: number | null; mate: number | null; best_uci: string | null }>("/analysis/evaluate", {
    method: "POST",
    json: { fen, depth },
  });
