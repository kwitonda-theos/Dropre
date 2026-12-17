import Link from "next/link";
import { districtHref, type DistrictDisplay } from "@/lib/forecast";
import type { Messages } from "@/lib/i18n";
import { displayValue, TIER_STYLES } from "./display";

interface DistrictTableProps {
  displays: DistrictDisplay[];
  selection: { season: string; issued: string };
  t: Messages;
}

export function DistrictTable({ displays, selection, t }: DistrictTableProps) {
  return (
    <section className="rounded border border-border bg-surface p-4 shadow-card">
      <h2
        id="district-table-heading"
        className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted"
      >
        {t.table.heading}
      </h2>
      <table aria-labelledby="district-table-heading" className="w-full border-collapse text-sm">
        <thead>
          <tr className="text-left text-xs text-muted">
            <th scope="col" className="pb-1 font-normal">{t.table.district}</th>
            <th scope="col" className="pb-1 font-normal">{t.table.tier}</th>
            <th scope="col" className="pb-1 text-right font-normal">{t.table.chance}</th>
          </tr>
        </thead>
        <tbody>
          {displays.map((display) => (
            <tr key={display.name} className="border-t border-border">
              <th scope="row" className="py-1.5 text-left font-normal">
                <Link href={districtHref(t.locale, display.name, selection)} className="text-accent underline">
                  {display.name}
                </Link>
              </th>
              <td className="py-1.5">
                <span
                  className={`rounded-full px-2 py-px text-xs uppercase tracking-wide ${TIER_STYLES[display.kind].swatch}`}
                >
                  {t.tiers[display.kind]}
                </span>
              </td>
              <td className="py-1.5 text-right tabular-nums">{displayValue(display, t)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
