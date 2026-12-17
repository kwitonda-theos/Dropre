import { format, formatDate, type Messages } from "@/lib/i18n";
import type { ForecastSummary } from "@/types/forecast";

/** Data dates and model version of the forecast shown, plus the disclaimer. */
export function Footer({ forecast, t }: { forecast?: ForecastSummary; t: Messages }) {
  return (
    <footer className="mx-auto mt-6 flex w-full max-w-content flex-wrap gap-6 border-t border-border px-6 pb-10 pt-4 text-xs text-muted">
      {forecast && (
        <>
          <span>{format(t.footer.issued, { date: formatDate(forecast.issue_date, t.locale) })}</span>
          <span>{format(t.footer.dataTo, { date: formatDate(forecast.data_as_of, t.locale) })}</span>
          <span>{format(t.footer.model, { version: forecast.model_version })}</span>
        </>
      )}
      <span>{t.footer.disclaimer}</span>
    </footer>
  );
}
