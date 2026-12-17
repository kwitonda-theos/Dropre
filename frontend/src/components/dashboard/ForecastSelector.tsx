import type { SeasonOption } from "@/lib/forecast";
import { format, formatDate, localePath, type Messages } from "@/lib/i18n";

interface ForecastSelectorProps {
  seasons: SeasonOption[];
  issueDates: string[];
  season: string;
  issued: string;
  t: Messages;
  action?: string; // the page the form submits to
}

const LABEL = "grid gap-1 text-xs uppercase tracking-wide text-muted";
const SELECT =
  "min-w-[170px] rounded border border-border bg-surface px-3 py-2 text-sm normal-case tracking-normal text-text focus:outline-2 focus:outline-offset-1 focus:outline-accent";

// A plain GET form: works without JavaScript and keeps the selection in the URL.
export function ForecastSelector({ seasons, issueDates, season, issued, t, action }: ForecastSelectorProps) {
  return (
    <form action={action ?? localePath(t.locale, "/")} method="get" className="flex flex-wrap items-end gap-3 print:hidden">
      <label className={LABEL}>
        {t.selector.season}
        <select name="season" defaultValue={season} className={SELECT}>
          {seasons.map((option) => (
            <option key={option.key} value={option.key}>
              {format(t.seasons[option.season], { year: option.year })}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        {t.selector.issueDate}
        <select name="issued" defaultValue={issued} className={SELECT}>
          {issueDates.map((date) => (
            <option key={date} value={date}>
              {formatDate(date, t.locale)}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        className="rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink focus:outline-2 focus:outline-offset-2 focus:outline-accent"
      >
        {t.selector.show}
      </button>
    </form>
  );
}
