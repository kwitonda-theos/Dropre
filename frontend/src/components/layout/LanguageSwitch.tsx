"use client";

import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { appPath, localePath, type Locale } from "@/lib/locale";

// Each language is named in itself, so a reader finds their own language.
const NAMES: Record<Locale, string> = { en: "English", rw: "Kinyarwanda" };

/** The same page and query in the target language. */
function otherLanguagePath(pathname: string, search: string, target: Locale): string {
  return localePath(target, `${appPath(pathname)}${search ? `?${search}` : ""}`);
}

/** A link to the current page, district, brief and forecast in the other language. */
export function LanguageSwitch({ locale }: { locale: Locale }) {
  const target: Locale = locale === "en" ? "rw" : "en";
  // The path is known only in the browser; until then the link opens the other language's home page.
  return (
    <Suspense fallback={<SwitchLink href={localePath(target, "/")} target={target} />}>
      <CurrentPageSwitch target={target} />
    </Suspense>
  );
}

function CurrentPageSwitch({ target }: { target: Locale }) {
  const href = otherLanguagePath(usePathname(), useSearchParams().toString(), target);
  return <SwitchLink href={href} target={target} />;
}

function SwitchLink({ href, target }: { href: string; target: Locale }) {
  return (
    <Link
      href={href}
      lang={target}
      hrefLang={target}
      className="rounded border border-border px-3 py-1 text-sm text-accent no-underline hover:border-accent"
    >
      {NAMES[target]}
    </Link>
  );
}
