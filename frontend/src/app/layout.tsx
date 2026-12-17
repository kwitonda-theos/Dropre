import type { Metadata } from "next";
import Link from "next/link";
import { NavLink } from "@/components/layout/NavLink";
import { getMessages, LOCALE } from "@/lib/i18n";
import "./globals.css";

const t = getMessages();

export const metadata: Metadata = {
  title: t.meta.title,
  description: t.meta.description,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang={LOCALE} className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <header className="border-b border-border bg-surface print:hidden">
          <div className="mx-auto flex max-w-content items-center gap-6 px-6 py-3">
            <Link href="/" className="text-xl font-bold text-text no-underline">
              {t.nav.brand}
            </Link>
            <nav aria-label={t.nav.label} className="flex gap-4 text-sm">
              <NavLink href="/">{t.nav.riskMap}</NavLink>
              <NavLink href="/track-record">{t.nav.trackRecord}</NavLink>
            </nav>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
