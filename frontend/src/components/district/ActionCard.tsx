import type { DisplayKind } from "@/lib/forecast";
import { getMessages } from "@/lib/i18n";
import type { Season } from "@/types/forecast";
import { Card } from "./Card";

const t = getMessages();

const BORDER: Record<DisplayKind, string> = {
  Normal: "border-tier-normal-ink",
  Watch: "border-tier-watch",
  Alert: "border-tier-alert",
  Warning: "border-tier-warning",
  noSkill: "border-tier-noskill-ink",
  noData: "border-tier-nodata-ink",
};

/** Fixed guidance per season and tier (or no skill), never written per district. */
export function ActionCard({ season, kind }: { season: Season; kind: DisplayKind }) {
  const action = kind === "noData" ? undefined : t.actions[season][kind];
  return (
    <Card id="action-heading" heading={t.action.heading}>
      {action ? (
        <div className={`rounded-r border-l-4 bg-notice-bg px-4 py-3 ${BORDER[kind]}`}>
          <p className="mb-2 font-semibold">{action.headline}</p>
          <ul className="list-disc pl-5 text-sm">
            {action.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p>{t.action.noData}</p>
      )}
      {action && <p className="mt-2 text-xs text-muted">{t.action.draft}</p>}
    </Card>
  );
}
