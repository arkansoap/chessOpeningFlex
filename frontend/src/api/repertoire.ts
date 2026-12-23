/** Calls of the repertoire: my move in each position, its coverage of my games, PGN in and out. */

import { api } from "./client";
import { gameParams } from "./games";
import type {
  Color,
  Coverage,
  Draft,
  Filters,
  PgnImportResult,
  RepertoireData,
  RepertoireEntry,
  RepertoireTree,
  ReviewItem,
  SetMoveResult,
} from "./types";

export interface DraftOptions {
  min_games: number;
  /** Between 0 and 1. */
  min_share: number;
  max_loss: number;
  /** `true` only shows the proposal, `false` writes it. */
  dry_run: boolean;
}

export const getRepertoire = (color: Color) => api<RepertoireData>(`/repertoire/${color}`);

/**
 * `move` in SAN or UCI; `source` says where the choice comes from ("manual", "leak").
 * My earlier moves of the line enter the repertoire too, where it has none.
 */
export const setMove = (color: Color, line: string[], move: string, source = "manual") =>
  api<SetMoveResult>(`/repertoire/${color}/entry`, {
    method: "PUT",
    json: { line: line.join(" "), move, source },
  });

export const setComment = (entryId: number, comment: string) =>
  api<RepertoireEntry>(`/repertoire/entry/${entryId}`, { method: "PATCH", json: { comment } });

export const removeEntry = (entryId: number) =>
  api<void>(`/repertoire/entry/${entryId}`, { method: "DELETE" });

export const getTree = (color: Color, filters: Filters) =>
  api<RepertoireTree>("/repertoire/tree", { params: gameParams(color, filters) });

export const getCoverage = (color: Color, filters: Filters) =>
  api<Coverage>("/repertoire/coverage", { params: gameParams(color, filters) });

export const getReview = (color: Color, limit = 30) =>
  api<ReviewItem[]>(`/repertoire/${color}/review`, { params: { limit } });

export const draft = (color: Color, filters: Filters, options: DraftOptions) =>
  api<Draft>("/repertoire/adopt", {
    method: "POST",
    json: options,
    params: gameParams(color, filters),
  });

/** A plain link: the browser downloads the file with the session cookie. */
export const exportUrl = (color: Color) => `/api/repertoire/${color}/export.pgn`;

export const importPgn = (color: Color, pgn: string, overwrite: boolean) =>
  api<PgnImportResult>(`/repertoire/${color}/import-pgn`, {
    method: "POST",
    text: pgn,
    params: { overwrite },
  });
