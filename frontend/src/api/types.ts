// Shapes of the API responses, mirroring the backend services.
// Identifiers are the integers of the database; dates are ISO strings with an offset.

/** Who is signed in (GET /api/auth/me). */
export interface Me {
  authenticated: boolean;
  username: string;
}

export type Color = "white" | "black";
export type Platform = "chesscom" | "lichess" | "pgn";
export type MyResult = "win" | "draw" | "loss";
export type Severity = "imprécision" | "erreur" | "gaffe";

export interface AccountInfo {
  username: string;
  last_synced_at: string | null;
}
export type Accounts = Record<"chesscom" | "lichess", AccountInfo | null>;

export interface JobState {
  kind: string;
  status: "idle" | "running" | "done" | "error" | "stopped";
  message: string;
  done: number;
  total: number;
  started_at: string | null;
  finished_at: string | null;
  error: string | null;
  result: Record<string, unknown>;
}

export interface GamesSummary {
  games: number;
  by_platform: Partial<Record<Platform, number>>;
  by_color: { white: number; black: number; unknown: number };
  last_played: string | null;
}

export interface GameSummary {
  id: number;
  platform: Platform;
  url: string | null;
  white: string;
  black: string;
  opponent: string | null;
  opponent_elo: number | null;
  my_color: Color | null;
  my_result: MyResult | null;
  result: string;
  time_class: string | null;
  played_at: string | null;
  eco: string | null;
  opening_name: string | null;
}

/** Evaluation from White's point of view. */
export interface Evaluation {
  cp: number | null;
  mate: number | null;
  depth?: number;
}

export interface MoveRow {
  san: string;
  uci: string;
  key_after: string;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  score: number;
  last_played: string | null;
  eval: Evaluation | null;
  // When I am to move:
  is_repertoire?: boolean;
  is_best?: boolean;
  loss?: number | null;
  severity?: Severity | null;
  // When the opponent is to move:
  covered?: boolean;
  answer?: string | null;
}

export interface RepertoireEntry {
  id: number;
  key: string;
  fen: string;
  line: string[];
  move_san: string;
  move_uci: string;
  comment: string | null;
  source: string;
  srs_level: number;
  due_at: string | null;
  last_reviewed_at: string | null;
  reviews: number;
  lapses: number;
  opening?: string | null;
}

export interface PositionView {
  key: string;
  fen: string;
  line: string[];
  color: Color;
  turn: Color;
  my_turn: boolean;
  opening: { eco: string; name: string } | null;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  score: number;
  moves: MoveRow[];
  repertoire: RepertoireEntry | null;
  /** The move that led here when it was mine, and whether it is my repertoire move. */
  last_move: { san: string; uci: string; is_repertoire: boolean; repertoire_move: string | null } | null;
  eval: (Evaluation & { best_san: string | null; best_uci: string | null; pv_san: string | null }) | null;
  recent_games: GameSummary[];
}

export interface OpeningVariation {
  name: string;
  eco: string | null;
  line: string;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  score: number;
  last_played: string | null;
}
export interface OpeningFamily {
  family: string;
  line: string;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  score: number;
  variations: OpeningVariation[];
}

export interface AnalysisStatus {
  engine_available: boolean;
  depth: number;
  total: number;
  pending: number;
  job: JobState;
}

/**
 * "open": nothing better in the repertoire yet; "fixed": another move is in the
 * repertoire; "relapse": fixed, then played again in a later game.
 */
export type LeakStatus = "open" | "fixed" | "relapse";

export interface Leak {
  key: string;
  line: string[];
  position_games: number;
  move: Omit<MoveRow, "eval">;
  best_san: string;
  best_uci: string;
  pv_san: string | null;
  severity: Severity;
  weight: number;
  status: LeakStatus;
  repertoire_move: string | null;
  /** Training level of the repertoire move, see LEVEL_LABELS. */
  repertoire_level: number | null;
  /** When the repertoire move was chosen, once the leak is fixed. */
  fixed_at: string | null;
  opening: string | null;
  loss: number;
  loss_cp: number | null;
}

export interface LeaksData {
  total: number;
  counts: Record<LeakStatus, number>;
  leaks: Leak[];
}

/** My earlier moves of a line, put into the repertoire along with a chosen move. */
export interface FillReport {
  added: { ply: number; san: string }[];
  /** Positions left alone: the repertoire holds another move there. */
  conflicts: { ply: number; san: string; repertoire_move: string }[];
}

export interface SetMoveResult extends RepertoireEntry {
  filled: FillReport;
}

/** One move of the repertoire tree (`GET /repertoire/tree`). */
export interface TreeNode {
  san: string;
  ply: number;
  /** Moves from the start, this one included. */
  line: string[];
  mine: boolean;
  /** My games through this move, with the filters. */
  games: number;
  /** My moves only. */
  entry_id?: number;
  srs_level?: number;
  comment?: string | null;
  /** Opponent's moves only: false when I have no move after it yet. */
  covered?: boolean;
  /** The position is expanded elsewhere in the tree. */
  transposition?: boolean;
  children: TreeNode[];
}

export interface RepertoireTree {
  color: Color;
  children: TreeNode[];
  placed: number;
  /** My moves the tree never reaches from the start. */
  unreached: { entry_id: number; line: string[]; move_san: string }[];
}

export interface RepertoireData {
  color: Color;
  name: string;
  entries: number;
  new: number;
  due: number;
  levels: Record<string, number>;
  items: RepertoireEntry[];
}

export interface PlayedCount {
  san: string;
  games: number;
}
export interface Gap {
  key: string;
  line: string[];
  games: number;
  played: PlayedCount[];
  last_played: string | null;
  opening: string | null;
}
export interface Deviation extends Gap {
  entry_id: number;
  expected: string;
}
export interface Coverage {
  color: Color;
  games: number;
  covered: number;
  with_deviation: number;
  with_gap: number;
  average_followed: number;
  gaps: Gap[];
  deviations: Deviation[];
}

export interface ReviewItem {
  game: GameSummary;
  status: "covered" | "deviation" | "gap";
  ply: number;
  line: string[];
  played: string | null;
  expected: string | null;
  entry_id: number | null;
  followed: number;
}

export interface DraftAddition {
  key: string;
  line: string[];
  games: number;
  san: string;
  uci: string;
  share: number;
  loss: number | null;
}
export interface DraftSkipped {
  key: string;
  line: string[];
  games: number;
  san: string;
  share: number;
  reason: "hesitation" | "leak" | "not_analysed";
  alternatives?: string[];
  loss?: number;
  best_san?: string;
}
export interface Draft {
  color: Color;
  additions: DraftAddition[];
  skipped: DraftSkipped[];
  added: number;
}

export interface Question {
  entry_id: number;
  color: Color;
  fen: string;
  line: string[];
  /** Name of the position before my move, for the hint; null at the start. */
  opening: { name: string; eco: string } | null;
  srs_level: number;
  is_new: boolean;
}
export interface NextQuestion {
  remaining: number;
  question: Question | null;
}
export interface AnswerResult {
  correct: boolean;
  entry: RepertoireEntry;
}
export interface ActivityDay {
  /** Local day of the server (Europe/Paris), `YYYY-MM-DD`. */
  date: string;
  reviews: number;
  correct: number;
}
export interface TrainingStats {
  days: ActivityDay[];
  colors: Record<Color, { entries: number; new: number; due: number; learned: number }>;
}

export interface LichessMove {
  san: string;
  uci: string;
  games: number;
  white: number;
  draws: number;
  black: number;
  average_rating: number | null;
}
export interface PgnUploadResult {
  found: number;
  imported: number;
  unknown_side: number;
  deviations: number;
}
export interface PgnImportResult {
  added: number;
  updated: number;
  kept: number;
}

export type LichessStats =
  | { available: false; reason: string }
  | {
      available: true;
      ratings: string;
      games: number;
      white: number;
      draws: number;
      black: number;
      moves: LichessMove[];
    };

/** Which of my games the statistics are computed on. */
export interface Filters {
  timeClasses: string[];
  /** Only games of the last N months; 0 = all. */
  months: number;
}
