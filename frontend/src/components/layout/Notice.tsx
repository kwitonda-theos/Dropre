import type { Messages } from "@/lib/i18n";

export function Notice({ t }: { t: Messages }) {
  return (
    <p className="mb-4 rounded border border-notice-border bg-notice-bg px-4 py-2 text-sm">
      <strong>{t.notice.strong}</strong> {t.notice.rest}
    </p>
  );
}
