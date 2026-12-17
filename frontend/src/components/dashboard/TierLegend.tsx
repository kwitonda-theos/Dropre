import type { Messages } from "@/lib/i18n";
import { DISPLAY_KINDS, TIER_STYLES } from "./display";

export function TierLegend({ t }: { t: Messages }) {
  return (
    <section className="rounded border border-border bg-surface p-4 shadow-card">
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">
        {t.legend.heading}
      </h2>
      <ul className="grid gap-2 text-sm">
        {DISPLAY_KINDS.map((kind) => (
          <li key={kind} className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-[18px] w-7 flex-none rounded-sm border border-tier-edge ${TIER_STYLES[kind].swatch}`}
            />
            <span>
              {t.tiers[kind]}
              {kind === "noSkill" && <small className="block text-muted">{t.legend.noSkill}</small>}
              {kind === "noData" && <small className="block text-muted">{t.legend.noData}</small>}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-muted">{t.map.note}</p>
    </section>
  );
}
