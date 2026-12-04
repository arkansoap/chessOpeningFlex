/** Calls of the training: the next position to answer, my answer, my progress. */

import { api } from "./client";
import type { AnswerResult, Color, NextQuestion, TrainingStats } from "./types";

export type Scope = Color | "any";
export type Mode = "due" | "all";

/** `exclude`: the entry just asked, not to get it again at once. */
export const getNext = (color: Scope, mode: Mode, exclude?: number) =>
  api<NextQuestion>("/training/next", { params: { color, mode, exclude } });

/** `reveal`: I gave up and asked for the answer, which counts as a wrong one. */
export const answer = (entryId: number, move: string, reveal = false) =>
  api<AnswerResult>("/training/answer", {
    method: "POST",
    json: { entry_id: entryId, move, reveal },
  });

export const getStats = () => api<TrainingStats>("/training/stats");
