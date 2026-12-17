import type { DisplayKind, DistrictDisplay } from "@/lib/forecast";
import { format, formatPercent, type Messages } from "@/lib/i18n";

// Full class names, so Tailwind can find them. Tier colours always appear with
// the tier name; the ink colour is the readable text colour on that fill, and
// the halo (the fill colour) keeps an enlarged label readable over its neighbours.
export const TIER_STYLES: Record<DisplayKind, { fill: string; ink: string; halo: string; swatch: string }> = {
  Normal: { fill: "fill-tier-normal", ink: "fill-tier-normal-ink", halo: "stroke-tier-normal", swatch: "bg-tier-normal text-tier-normal-ink" },
  Watch: { fill: "fill-tier-watch", ink: "fill-tier-watch-ink", halo: "stroke-tier-watch", swatch: "bg-tier-watch text-tier-watch-ink" },
  Alert: { fill: "fill-tier-alert", ink: "fill-tier-alert-ink", halo: "stroke-tier-alert", swatch: "bg-tier-alert text-tier-alert-ink" },
  Warning: { fill: "fill-tier-warning", ink: "fill-tier-warning-ink", halo: "stroke-tier-warning", swatch: "bg-tier-warning text-tier-warning-ink" },
  noSkill: { fill: "fill-[url(#noskill-hatch)]", ink: "fill-tier-noskill-ink", halo: "stroke-tier-noskill", swatch: "bg-noskill-hatch text-tier-noskill-ink" },
  noData: { fill: "fill-tier-nodata", ink: "fill-tier-nodata-ink", halo: "stroke-tier-nodata", swatch: "bg-tier-nodata text-tier-nodata-ink" },
};

export const DISPLAY_KINDS: DisplayKind[] = ["Normal", "Watch", "Alert", "Warning", "noSkill", "noData"];

/** "44%", "hist. 16%" where the model has no skill, or "" when there is no data. */
export function displayValue(display: DistrictDisplay, t: Messages): string {
  if (display.value === null) return "";
  const percent = formatPercent(display.value, t.locale);
  return display.kind === "noSkill" ? format(t.map.historical, { percent }) : percent;
}
