const DATE = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const DATE_TIME = new Intl.DateTimeFormat("fr-FR", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});

/** The API sends ISO timestamps with their offset; they are shown in the device's time zone. */
export function formatDate(iso: string | null | undefined): string {
  return iso ? DATE.format(new Date(iso)) : "";
}

export function formatDateTime(iso: string | null | undefined): string {
  return iso ? DATE_TIME.format(new Date(iso)) : "";
}

/** `YYYY-MM-DD` of a date in the device's time zone (`toISOString` would give the UTC day). */
export function localDay(date: Date): string {
  const two = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

export function percent(part: number, total: number): string {
  return total > 0 ? `${Math.round((100 * part) / total)} %` : "–";
}

export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${count} ${count > 1 ? pluralForm : singular}`;
}

export const TIME_CLASS_LABELS: Record<string, string> = {
  bullet: "Bullet",
  blitz: "Blitz",
  rapid: "Rapide",
  classical: "Classique",
  daily: "Différé",
};

export const PLATFORM_LABELS: Record<string, string> = {
  chesscom: "chess.com",
  lichess: "Lichess",
  pgn: "PGN",
};

/** Themes of a tactics exercise (backend: tactics/themes.py). */
export const THEME_LABELS: Record<string, string> = {
  mate_in_1: "Mat en 1",
  mate_in_2: "Mat en 2",
  mate_in_3: "Mat en 3",
  mate: "Mat",
  fork: "Fourchette",
  pin: "Clouage",
  skewer: "Enfilade",
  discovered_attack: "Attaque à la découverte",
  hanging_piece: "Pièce non défendue",
  promotion: "Promotion",
};

/** Delay before an exercise comes back, by level (backend: tactics/training.py). */
export const EXERCISE_LEVEL_LABELS = ["", "3 j", "1 sem.", "2 sem.", "1 mois", "3 mois", "6 mois"];

/** Delay before the next review at each level of the spaced repetition (backend: repertoire/srs.py). */
export const LEVEL_LABELS = ["à apprendre", "4 h", "1 j", "3 j", "1 sem.", "2 sem.", "1 mois", "3 mois", "6 mois"];

/** CSS suffix of a severity given by the API in French. */
export function severityClass(severity: string): string {
  return severity === "gaffe" ? "blunder" : severity === "erreur" ? "mistake" : "inaccuracy";
}
