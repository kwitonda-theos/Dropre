import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";
import { LanguageSwitch } from "@/components/layout/LanguageSwitch";
import { NavLink } from "@/components/layout/NavLink";
import { getMessages, localePath, type Locale } from "@/lib/i18n";
import "@/app/globals.css";

export function rootMetadata(locale: Locale): Metadata {
  const t = getMessages(locale);
  return { title: t.meta.title, description: t.meta.description };
}

/** The page frame for one language: `<html lang>`, the site header and the page. */
export function RootLayout({ locale, children }: { locale: Locale; children: ReactNode }) {
  const t = getMessages(locale);
  return (
    <html lang={locale} className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <header className="border-b border-border bg-surface print:hidden">
          <div className="mx-auto flex max-w-content items-center gap-6 px-6 py-3">
            <Link href={localePath(locale, "/")} className="text-xl font-bold text-text no-underline">
              {t.nav.brand}
            </Link>
            <nav aria-label={t.nav.label} className="flex gap-4 text-sm">
              <NavLink href={localePath(locale, "/")}>{t.nav.riskMap}</NavLink>
              <NavLink href={localePath(locale, "/track-record")}>{t.nav.trackRecord}</NavLink>
            </nav>
            <div className="ml-auto">
              <LanguageSwitch locale={locale} />
            </div>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
