/** Calls of the repertoire: my move in each position, its coverage of my games, PGN in and out. */

import { api } from "./client";
import { gameParams } from "./games";
import type {
  BranchResult,
  Color,
  Coverage,
  Draft,
  Filters,
  PgnImportResult,
  RepertoireData,
  RepertoireEntry,
  RepertoireSummary,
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

export const listRepertoires = () => api<RepertoireSummary[]>("/repertoires");

export const createRepertoire = (name: string, color: Color) =>
  api<RepertoireSummary>("/repertoires", { method: "POST", json: { name, color } });

export const renameRepertoire = (id: number, name: string) =>
  api<RepertoireSummary>(`/repertoires/${id}`, { method: "PATCH", json: { name } });

export const deleteRepertoire = (id: number) =>
  api<{ deleted_moves: number }>(`/repertoires/${id}`, { method: "DELETE" });

export const getRepertoire = (id: number) => api<RepertoireData>(`/repertoires/${id}`);

/**
 * `move` in SAN or UCI; `source` says where the choice comes from ("manual", "leak").
 * My earlier moves of the line enter the repertoire too, where it has none.
 */
export const setMove = (repertoireId: number, line: string[], move: string, source = "manual") =>
  api<SetMoveResult>(`/repertoires/${repertoireId}/entry`, {
    method: "PUT",
    json: { line: line.join(" "), move, source },
  });

export const setComment = (entryId: number, comment: string) =>
  api<RepertoireEntry>(`/repertoire/entry/${entryId}`, { method: "PATCH", json: { comment } });

export const removeEntry = (entryId: number) =>
  api<void>(`/repertoire/entry/${entryId}`, { method: "DELETE" });

export const getTree = (repertoireId: number, color: Color, filters: Filters) =>
  api<RepertoireTree>(`/repertoires/${repertoireId}/tree`, { params: gameParams(color, filters) });

/** The branch from the position reached by `line` goes to (or is copied into) `target`. */
export const moveBranch = (repertoireId: number, line: string[], target: number, mode: "move" | "copy") =>
  api<BranchResult>(`/repertoires/${repertoireId}/branch`, {
    method: "POST",
    json: { line: line.join(" "), target, mode },
  });

/** `repertoireId`: only the games that followed it. */
export const getCoverage = (color: Color, filters: Filters, repertoireId?: number) =>
  api<Coverage>("/repertoire/coverage", {
    params: { ...gameParams(color, filters), repertoire: repertoireId },
  });

export const getReview = (color: Color, limit = 30, repertoireId?: number) =>
  api<ReviewItem[]>(`/repertoire/${color}/review`, { params: { limit, repertoire: repertoireId } });

export const draft = (repertoireId: number, color: Color, filters: Filters, options: DraftOptions) =>
  api<Draft>(`/repertoires/${repertoireId}/adopt`, {
    method: "POST",
    json: options,
    params: gameParams(color, filters),
  });

/** A plain link: the browser downloads the file with the session cookie. */
export const exportUrl = (repertoireId: number) => `/api/repertoires/${repertoireId}/export.pgn`;

export const importPgn = (repertoireId: number, pgn: string, overwrite: boolean) =>
  api<PgnImportResult>(`/repertoires/${repertoireId}/import-pgn`, {
    method: "POST",
    text: pgn,
    params: { overwrite },
  });
