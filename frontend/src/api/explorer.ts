/** Calls of the opening tree: one position, my results by opening, Lichess statistics. */

import { api } from "./client";
import { gameParams } from "./games";
import type { Color, Filters, LichessStats, OpeningFamily, PositionView } from "./types";

export const getPosition = (color: Color, filters: Filters, line: string[], signal?: AbortSignal) =>
  api<PositionView>("/explorer/position", {
    params: { ...gameParams(color, filters), line: line.join(" ") },
    signal,
  });

export const getOpenings = (color: Color, filters: Filters) =>
  api<OpeningFamily[]>("/explorer/openings", { params: gameParams(color, filters) });

export const getLichess = (line: string[], rating: number) =>
  api<LichessStats>("/explorer/lichess", { params: { line: line.join(" "), rating } });
