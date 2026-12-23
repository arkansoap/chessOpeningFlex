/** Calls of the training: the next position to answer, my answer, my progress. */

import { api } from "./client";
import type { AnswerResult, Color, NextQuestion, TrainingStats } from "./types";

/** A colour, everything, or one repertoire (its id). */
export type Scope = Color | "any" | number;
export type Mode = "due" | "all";

/** `exclude`: the entry just asked, not to get it again at once. */
export const getNext = (scope: Scope, mode: Mode, exclude?: number) =>
  api<NextQuestion>("/training/next", {
    params:
      typeof scope === "number"
        ? { color: "any", repertoire: scope, mode, exclude }
        : { color: scope, mode, exclude },
  });

/**
 * `reveal`: I gave up and asked for the answer, which counts as a wrong one.
 * `strict`: training one repertoire, the move of another one is not accepted.
 */
export const answer = (entryId: number, move: string, reveal = false, strict = false) =>
  api<AnswerResult>("/training/answer", {
    method: "POST",
    json: { entry_id: entryId, move, reveal, strict },
  });

export const getStats = () => api<TrainingStats>("/training/stats");
