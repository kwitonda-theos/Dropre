import Link from "next/link";
import { Shell } from "@/components/layout/Shell";
import { getMessages } from "@/lib/i18n";

const t = getMessages();

export default function NotFound() {
  return (
    <Shell heading={t.notFound.heading}>
      {t.notFound.text}{" "}
      <Link href="/" className="text-accent underline">
        {t.notFound.link}
      </Link>
    </Shell>
  );
}
