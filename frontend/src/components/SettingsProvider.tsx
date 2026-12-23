import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { Color, Filters } from "../api/types";
import { SettingsContext } from "../hooks/useSettings";
import type { LeakSettings, Settings } from "../hooks/useSettings";

const STORAGE_KEY = "chessopeningflex.settings";
const DEFAULTS: Settings = {
  color: "white",
  filters: { timeClasses: [], months: 0 },
  rating: 1500,
  leaks: { minLoss: 5, minGames: 2 },
  activeRepertoires: {},
};

function load(): Settings {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    return {
      ...DEFAULTS,
      ...stored,
      filters: { ...DEFAULTS.filters, ...stored.filters },
      leaks: { ...DEFAULTS.leaks, ...stored.leaks },
      activeRepertoires: { ...stored.activeRepertoires },
    };
  } catch {
    return DEFAULTS;
  }
}

/** Holds the colour, the game filters and the leak thresholds (hooks/useSettings.ts) and remembers them. */
export default function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(load);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
    } catch {
      // Private browsing: the choice simply does not survive a reload.
    }
  }, [settings]);

  const setColor = useCallback((color: Color) => setSettings((s) => ({ ...s, color })), []);
  const setFilters = useCallback((filters: Filters) => setSettings((s) => ({ ...s, filters })), []);
  const setRating = useCallback((rating: number) => setSettings((s) => ({ ...s, rating })), []);
  const setLeaks = useCallback((leaks: LeakSettings) => setSettings((s) => ({ ...s, leaks })), []);
  const setActiveRepertoire = useCallback(
    (color: Color, id: number) =>
      setSettings((s) => ({ ...s, activeRepertoires: { ...s.activeRepertoires, [color]: id } })),
    [],
  );

  const value = useMemo(
    () => ({ ...settings, setColor, setFilters, setRating, setLeaks, setActiveRepertoire }),
    [settings, setColor, setFilters, setRating, setLeaks, setActiveRepertoire],
  );
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}
