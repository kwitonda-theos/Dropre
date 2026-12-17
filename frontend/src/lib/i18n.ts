import en from "@/messages/en.json";

// English ships first; Kinyarwanda (feature 21) adds a second messages file.
export const LOCALE = "en";

export type Messages = typeof en;

export function getMessages(): Messages {
  return en;
}

/** Fill `{name}` placeholders in a message. Unknown placeholders are left as is. */
export function format(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) =>
    key in values ? String(values[key]) : match,
  );
}

/** "28 Feb 2027" for an ISO date (YYYY-MM-DD), read as a calendar date. */
export function formatDate(isoDate: string): string {
  return new Intl.DateTimeFormat(LOCALE === "en" ? "en-GB" : LOCALE, {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${isoDate}T00:00:00Z`));
}

/** "44%", or "13.6%" with one digit. */
export function formatPercent(value: number, digits = 0): string {
  const factor = 10 ** digits;
  return `${(Math.round(value * 100 * factor) / factor).toFixed(digits)}%`;
}

/** "+2.9%" or "-1.2%": a percent change with its sign, one digit by default. */
export function formatSignedPercent(value: number, digits = 1): string {
  const percent = formatPercent(value, digits);
  return value > 0 && !percent.startsWith("0") ? `+${percent}` : percent;
}

/** A plain number with at most `digits` decimals, in the page language. */
export function formatNumber(value: number, digits = 1): string {
  return new Intl.NumberFormat(LOCALE, { maximumFractionDigits: digits }).format(value);
}

/** "Jan" or, with the year, "Jan 2027", for a calendar month (1-12). */
export function formatMonth(year: number, month: number, withYear = false): string {
  return new Intl.DateTimeFormat(LOCALE === "en" ? "en-GB" : LOCALE, {
    month: "short",
    ...(withYear ? { year: "numeric" } : {}),
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, 1)));
}
