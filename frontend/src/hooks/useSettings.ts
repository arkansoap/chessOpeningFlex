import { createContext, useContext } from "react";

import type { Color, Filters } from "../api/types";

export interface Settings {
  /** Side whose games and repertoire are shown. */
  color: Color;
  filters: Filters;
  /** My approximate rating, for the "players of my level" statistics. */
  rating: number;
}

export interface SettingsContextValue extends Settings {
  setColor: (color: Color) => void;
  setFilters: (filters: Filters) => void;
  setRating: (rating: number) => void;
}

/** Filled by components/SettingsProvider.tsx. */
export const SettingsContext = createContext<SettingsContextValue | null>(null);

/** Colour and game filters, shared by every screen and remembered on the device. */
export function useSettings(): SettingsContextValue {
  const value = useContext(SettingsContext);
  if (!value) throw new Error("useSettings must be used inside SettingsProvider");
  return value;
}
