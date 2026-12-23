/** Whether a move of mine kept a forced mate, asked to the engine of the browser. */

import { evaluateOnServer } from "../api/tactics";
import type { Color } from "../api/types";
import { getEngine } from "../engine/stockfish";

export interface MateCheck {
  /** My moves still needed to mate, or null when the mate is gone. */
  mateIn: number | null;
  /** The opponent's best defence, in UCI. */
  reply: string | null;
}

const DEPTH = 18;
const BROWSER_TIMEOUT_MS = 20_000;

/** One search of the browser engine, to the end. */
function searchInBrowser(fen: string): Promise<{ mate: number | null; reply: string | null }> {
  const engine = getEngine();
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Moteur trop lent")), BROWSER_TIMEOUT_MS);
    engine
      .init()
      .then(() =>
        engine.analyse(fen, { multiPv: 1, maxDepth: DEPTH }, (analysis) => {
          if (!analysis.finished) return;
          clearTimeout(timer);
          const best = analysis.lines[0];
          resolve({ mate: best?.mate ?? null, reply: best?.pvUci[0] ?? null });
        }),
      )
      .catch((error: unknown) => {
        clearTimeout(timer);
        reject(error instanceof Error ? error : new Error(String(error)));
      });
  });
}

/**
 * `fen`: the position after my move, the opponent to play. The browser engine answers;
 * when it cannot run, the server's does.
 */
export async function checkMate(fen: string, me: Color): Promise<MateCheck> {
  let found: { mate: number | null; reply: string | null };
  try {
    found = await searchInBrowser(fen);
  } catch {
    const row = await evaluateOnServer(fen, DEPTH);
    found = { mate: row.mate, reply: row.best_uci };
  }
  // Scores are from White's side: a mate for me is positive when I am White.
  const mine = found.mate === null ? null : me === "white" ? found.mate : -found.mate;
  return { mateIn: mine !== null && mine > 0 ? mine : null, reply: found.reply };
}
