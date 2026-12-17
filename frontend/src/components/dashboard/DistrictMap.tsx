import { districtHref, type DistrictDisplay } from "@/lib/forecast";
import { format, type Messages } from "@/lib/i18n";
import type { DistrictMapData } from "@/lib/map";
import { displayValue, TIER_STYLES } from "./display";

// Districts smaller than this (viewBox units squared), such as Kigali's, get smaller labels.
const SMALL_AREA = 2500;

interface DistrictMapProps {
  map: DistrictMapData;
  displays: DistrictDisplay[];
  label: string;
  selection: { season: string; issued: string };
  t: Messages;
}

export function DistrictMap({ map, displays, label, selection, t }: DistrictMapProps) {
  const byName = new Map(displays.map((display) => [display.name, display]));
  const noData = (name: string): DistrictDisplay => ({ name, kind: "noData", value: null });

  return (
    <svg
      viewBox={`0 0 ${map.width} ${map.height}`}
      role="img"
      aria-label={label}
      className="h-auto w-full"
    >
      <defs>
        <pattern
          id="noskill-hatch"
          width="8"
          height="8"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <rect width="8" height="8" className="fill-tier-noskill" />
          <rect width="2" height="8" className="fill-tier-hatch" />
        </pattern>
      </defs>
      <g>
        {map.shapes.map((shape) => {
          const display = byName.get(shape.name) ?? noData(shape.name);
          const value = displayValue(display, t);
          return (
            <a key={shape.name} href={districtHref(t.locale, shape.name, selection)} tabIndex={-1}>
              <path
                d={shape.path}
                fillRule="evenodd"
                strokeWidth={0.75}
                strokeLinejoin="round"
                className={`${TIER_STYLES[display.kind].fill} stroke-text/30`}
              >
                <title>
                  {format(t.map.districtTitle, {
                    name: shape.name,
                    tier: t.tiers[display.kind],
                    value,
                  })}
                </title>
              </path>
            </a>
          );
        })}
      </g>
      {/* Labels sit above every district. Hovering one enlarges it with a halo in its
          tier colour, so small districts' labels (Kigali's) can be read. Districts and
          labels link to district pages by mouse only: the svg is one image to assistive
          technology, and the table's links serve the keyboard. */}
      <g textAnchor="middle">
        {map.shapes.map((shape) => {
          const display = byName.get(shape.name) ?? noData(shape.name);
          const small = shape.area < SMALL_AREA;
          const value = displayValue(display, t);
          return (
            <a key={shape.name} href={districtHref(t.locale, shape.name, selection)} tabIndex={-1}>
              <text
                x={shape.labelX}
                y={shape.labelY}
                fontSize={small ? 7 : 11}
                strokeWidth={0}
                strokeLinejoin="round"
                className={`${TIER_STYLES[display.kind].ink} ${TIER_STYLES[display.kind].halo} origin-center cursor-pointer transition-[scale] duration-150 [paint-order:stroke] [transform-box:fill-box] hover:[stroke-width:3px] ${small ? "hover:scale-[2.2]" : "hover:scale-150"}`}
              >
                <tspan x={shape.labelX} dy="-0.2em" fontWeight={600}>
                  {shape.name}
                </tspan>
                <tspan x={shape.labelX} dy="1.15em">
                  {value ? `${t.tiers[display.kind]} ${value}` : t.tiers[display.kind]}
                </tspan>
              </text>
            </a>
          );
        })}
      </g>
    </svg>
  );
}
