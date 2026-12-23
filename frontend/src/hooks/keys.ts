/**
 * The keys of the React Query cache, all in one place.
 *
 * A key names a resource in the cache. Keys are hierarchical: invalidating ["repertoire"]
 * also refreshes ["repertoire", "white"] and ["repertoire", "coverage", …].
 *
 * Everything in this app is derived from two things, my games and my repertoire, and
 * most screens read both: a move added to the repertoire changes the tree, the leaks,
 * the coverage and the training queue. Rather than have each write list what it touches,
 * the three functions at the bottom say it once.
 */

import type { QueryClient } from "@tanstack/react-query";

import type { Mode, Scope } from "../api/training";
import type { Color, ExerciseFilters, Filters, MissedFilters } from "../api/types";

export const authKeys = {
  /** Who is signed in: read by the whole app (components/RequireAuth.tsx). */
  me: ["auth", "me"] as const,
};

export const gameKeys = {
  all: ["games"] as const,
  accounts: ["games", "accounts"] as const,
  summary: ["games", "summary"] as const,
  /** State of the sync job running on the server. */
  sync: ["games", "sync"] as const,
};

export const analysisKeys = {
  all: ["analysis"] as const,
  /** How much is analysed, with the state of the analysis job. */
  status: ["analysis", "status"] as const,
  leaksAll: ["analysis", "leaks"] as const,
  leaks: (color: Color, filters: Filters, minLoss: number, minGames: number) =>
    ["analysis", "leaks", color, filters, minLoss, minGames] as const,
};

export const explorerKeys = {
  all: ["explorer"] as const,
  position: (color: Color, filters: Filters, line: string, repertoireId?: number) =>
    ["explorer", "position", color, filters, line, repertoireId ?? 0] as const,
  openings: (color: Color, filters: Filters) => ["explorer", "openings", color, filters] as const,
};

export const lichessKeys = {
  /** Other people's games: nothing I do in the app changes them. */
  stats: (line: string, rating: number) => ["lichess", line, rating] as const,
};

export const repertoireKeys = {
  all: ["repertoire"] as const,
  list: ["repertoire", "list"] as const,
  one: (id: number) => ["repertoire", "one", id] as const,
  coverage: (color: Color, filters: Filters, id?: number) =>
    ["repertoire", "coverage", color, filters, id ?? 0] as const,
  tree: (id: number, filters: Filters) => ["repertoire", "tree", id, filters] as const,
  review: (color: Color, limit: number, id?: number) => ["repertoire", "review", color, limit, id ?? 0] as const,
};

export const tacticsKeys = {
  all: ["tactics"] as const,
  /** How much of my games is scanned, with the state of the scan. */
  status: ["tactics", "status"] as const,
  missedAll: ["tactics", "missed"] as const,
  missed: (filters: MissedFilters, limit: number) => ["tactics", "missed", filters, limit] as const,
  /**
   * One draw of the exercise series. Outside "tactics" on purpose: the end of a scan
   * refreshes everything under it, and must not swap the exercise being solved.
   */
  exercise: (filters: ExerciseFilters, n: number) => ["exercise", filters, n] as const,
};

export const trainingKeys = {
  all: ["training"] as const,
  stats: ["training", "stats"] as const,
};

export const questionKeys = {
  /**
   * One position asked by the training, numbered by `draw` (hooks/useTraining.ts). Apart
   * from "training" on purpose: refreshing the progress must not swap the question that
   * is being answered.
   */
  draw: (scope: Scope, mode: Mode, draw: number) => ["question", scope, mode, draw] as const,
};

/** New games arrived: every figure of the app may have moved. */
export function gamesChanged(client: QueryClient) {
  for (const queryKey of [gameKeys.all, analysisKeys.all, explorerKeys.all, repertoireKeys.all, trainingKeys.all]) {
    void client.invalidateQueries({ queryKey });
  }
}

/** The engine evaluated more positions: the tree and the leaks show them. */
export function analysisChanged(client: QueryClient) {
  for (const queryKey of [analysisKeys.all, explorerKeys.all]) {
    void client.invalidateQueries({ queryKey });
  }
}

/** A move was chosen, changed or removed, or its review level moved. */
export function repertoireChanged(client: QueryClient) {
  for (const queryKey of [repertoireKeys.all, explorerKeys.all, analysisKeys.leaksAll, trainingKeys.all]) {
    void client.invalidateQueries({ queryKey });
  }
}
