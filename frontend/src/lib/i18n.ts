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

export function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}
