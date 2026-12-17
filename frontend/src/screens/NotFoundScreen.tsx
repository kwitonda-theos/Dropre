import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { getMessages, localePath, type Locale } from "@/lib/i18n";

/** The 404 page in the page language. */
export function NotFoundScreen({ locale }: { locale: Locale }) {
  const t = getMessages(locale);
  return (
    <Shell heading={t.notFound.heading} t={t}>
      {t.notFound.text}{" "}
      <Link href={localePath(locale, "/")} className="text-accent underline">
        {t.notFound.link}
      </Link>
    </Shell>
  );
}
