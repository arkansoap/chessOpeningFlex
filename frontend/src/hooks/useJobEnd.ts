import { useEffect, useRef } from "react";

import type { JobState } from "../api/types";

/** How often a running job of the server is asked for its progress. */
export const JOB_POLL_MS = 1200;

/** For `refetchInterval`: poll while the job runs, stop as soon as it does not. */
export function pollWhileRunning(job: JobState | undefined): number | false {
  return job?.status === "running" ? JOB_POLL_MS : false;
}

/**
 * Calls `onEnd` once when a background job of the server (sync, analysis) goes from
 * running to anything else: finished, stopped or failed.
 */
export function useJobEnd(job: JobState | undefined, onEnd: () => void) {
  const running = job?.status === "running";
  const wasRunning = useRef(false);
  // The latest callback, without making the effect below run again when it changes.
  const latest = useRef(onEnd);
  useEffect(() => {
    latest.current = onEnd;
  });

  useEffect(() => {
    if (wasRunning.current && !running) latest.current();
    wasRunning.current = running;
  }, [running]);
}
