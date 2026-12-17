import type { Metadata } from "next";
import Link from "next/link";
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
        <header className="border-b border-border bg-surface">
          <div className="mx-auto flex max-w-content items-center gap-6 px-6 py-3">
            <Link href="/" className="text-xl font-bold text-text no-underline">
              {t.nav.brand}
            </Link>
            <nav aria-label={t.nav.label} className="flex gap-4 text-sm">
              <Link
                href="/"
                aria-current="page"
                className="border-b-2 border-accent py-1 text-text no-underline"
              >
                {t.nav.riskMap}
              </Link>
            </nav>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
