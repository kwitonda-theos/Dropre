// Languages and their URL prefixes. No message files here, so client components can use it.

// English at unprefixed URLs, Kinyarwanda under /rw.
export const LOCALES = ["en", "rw"] as const;
export type Locale = (typeof LOCALES)[number];
export const DEFAULT_LOCALE: Locale = "en";

export function isLocale(value: string): value is Locale {
  return (LOCALES as readonly string[]).includes(value);
}

/**
 * An app path ("/", "/track-record", "/?season=2027B") in the given language:
 * unchanged for English, under "/rw" for Kinyarwanda.
 */
export function localePath(locale: Locale, path: string): string {
  if (locale === DEFAULT_LOCALE) return path;
  return path === "/" || path.startsWith("/?") ? `/${locale}${path.slice(1)}` : `/${locale}${path}`;
}

/** The app path of a URL path in any language: "/rw/track-record" becomes "/track-record". */
export function appPath(pathname: string): string {
  for (const locale of LOCALES) {
    if (locale === DEFAULT_LOCALE) continue;
    if (pathname === `/${locale}`) return "/";
    if (pathname.startsWith(`/${locale}/`)) return pathname.slice(locale.length + 1);
  }
  return pathname;
}
