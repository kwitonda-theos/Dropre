import en from "@/messages/en.json";
import rw from "@/messages/rw.json";
import type { Locale } from "@/lib/locale";

export { DEFAULT_LOCALE, isLocale, localePath, LOCALES, type Locale } from "@/lib/locale";

/** A page's messages, with the locale they are written in. */
export type Messages = typeof en & { locale: Locale };

// Each file must have exactly the other's keys: `rw satisfies typeof en` fails on a
// key missing from rw.json, and `en satisfies typeof rw` on an extra one.
const MESSAGES: Record<Locale, Messages> = {
  en: { ...(en satisfies typeof rw), locale: "en" },
  // Draft by Claude, awaiting native-speaker review (feature 21c): see messages/README.md.
  rw: { ...(rw satisfies typeof en), locale: "rw" },
};

export function getMessages(locale: Locale): Messages {
  return MESSAGES[locale];
}

/** Fill `{name}` placeholders in a message. Unknown placeholders are left as is. */
export function format(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) =>
    key in values ? String(values[key]) : match,
  );
}

// English dates read "28 Feb 2027", as in British usage.
const dateLocale = (locale: Locale) => (locale === "en" ? "en-GB" : locale);

/** "28 Feb 2027" for an ISO date (YYYY-MM-DD), read as a calendar date. */
export function formatDate(isoDate: string, locale: Locale): string {
  return new Intl.DateTimeFormat(dateLocale(locale), {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${isoDate}T00:00:00Z`));
}

/** "44%", or "13.6%" with one digit, in the page language. */
export function formatPercent(value: number, locale: Locale, digits = 0): string {
  const factor = 10 ** digits;
  // `|| 0` turns -0 into 0, so "-0.0%" never shows.
  const rounded = Math.round(value * 100 * factor) / factor || 0;
  const number = new Intl.NumberFormat(locale, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  }).format(rounded);
  return `${number}%`;
}

/** "+2.9%" or "-1.2%": a percent change with its sign, one digit by default. */
export function formatSignedPercent(value: number, locale: Locale, digits = 1): string {
  const percent = formatPercent(value, locale, digits);
  return value > 0 && !percent.startsWith("0") ? `+${percent}` : percent;
}

/** A plain number with at most `digits` decimals, in the page language. */
export function formatNumber(value: number, locale: Locale, digits = 1): string {
  return new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(value);
}

/** "Jan" or, with the year, "Jan 2027", for a calendar month (1-12). */
export function formatMonth(year: number, month: number, locale: Locale, withYear = false): string {
  return new Intl.DateTimeFormat(dateLocale(locale), {
    month: "short",
    ...(withYear ? { year: "numeric" } : {}),
    timeZone: "UTC",
  }).format(new Date(Date.UTC(year, month - 1, 1)));
}
