import { getMessages } from "@/lib/i18n";

const t = getMessages();

export function Notice() {
  return (
    <p className="mb-4 rounded border border-notice-border bg-notice-bg px-4 py-2 text-sm">
      <strong>{t.notice.strong}</strong> {t.notice.rest}
    </p>
  );
}
