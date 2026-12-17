import Link from "next/link";
import { Suspense } from "react";
import { DistrictMap } from "@/components/dashboard/DistrictMap";
import { DistrictTable } from "@/components/dashboard/DistrictTable";
import { ForecastSelector } from "@/components/dashboard/ForecastSelector";
import { TierLegend } from "@/components/dashboard/TierLegend";
import { Footer } from "@/components/layout/Footer";
import { Notice } from "@/components/layout/Notice";
import { Shell } from "@/components/layout/Shell";
import { ApiError, getDistrictMap, getForecast, listForecasts } from "@/lib/api";
import { districtDisplays, resolveSelection, seasonKey, single } from "@/lib/forecast";
import { format, formatDate, getMessages, localePath, type Locale, type Messages } from "@/lib/i18n";
import type { Forecast } from "@/types/forecast";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** The risk map: `/` in English, `/rw` in Kinyarwanda. */
export function HomeScreen({ locale, searchParams }: { locale: Locale; searchParams: SearchParams }) {
  const t = getMessages(locale);
  return (
    <Suspense fallback={<Shell heading={t.dashboard.heading} t={t}>{t.dashboard.loading}</Shell>}>
      <Dashboard searchParams={searchParams} t={t} />
    </Suspense>
  );
}

async function Dashboard({ searchParams, t }: { searchParams: SearchParams; t: Messages }) {
  const params = await searchParams;

  let summaries;
  try {
    summaries = await listForecasts();
  } catch (error) {
    if (error instanceof ApiError) return <ServiceError t={t} />;
    throw error;
  }

  const selection = resolveSelection(summaries, single(params.season), single(params.issued));
  if (selection.kind === "empty") {
    return <Shell heading={t.dashboard.heading} t={t}>{t.dashboard.noForecast}</Shell>;
  }
  if (selection.kind === "notFound") {
    return (
      <Shell heading={t.dashboard.heading} t={t}>
        {t.dashboard.notFound}{" "}
        <Link href={localePath(t.locale, "/")} className="text-accent underline">
          {t.dashboard.notFoundLink}
        </Link>
      </Shell>
    );
  }

  let forecast: Forecast;
  let map;
  try {
    [forecast, map] = await Promise.all([getForecast(selection.summary), getDistrictMap()]);
  } catch (error) {
    if (error instanceof ApiError) return <ServiceError t={t} />;
    throw error;
  }

  const { year, season, issue_date } = forecast;
  const seasonName = format(t.seasons[season], { year });
  const query = { season: seasonKey(forecast), issued: issue_date };
  const displays = districtDisplays(
    map.shapes.map((shape) => shape.name),
    forecast.rows,
  );

  return (
    <>
      <main className="mx-auto w-full max-w-content flex-1 p-6">
        <div className="mb-4 flex flex-wrap items-end gap-6">
          <div className="mr-auto">
            <h1 className="text-[1.75rem] font-semibold">
              {format(t.dashboard.headingWithSeason, { season: seasonName })}
            </h1>
            <p className="mt-1 text-sm text-muted">
              {format(t.dashboard.subtitle, { months: t.seasonMonths[season], year })}
            </p>
          </div>
          <ForecastSelector
            seasons={selection.seasons}
            issueDates={selection.issueDates}
            season={query.season}
            issued={issue_date}
            t={t}
          />
        </div>
        <Notice t={t} />
        <div className="grid items-start gap-6 lg:grid-cols-[1fr_300px]">
          <section
            aria-labelledby="map-heading"
            className="rounded border border-border bg-surface p-4 shadow-card"
          >
            <h2
              id="map-heading"
              className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted"
            >
              {t.map.heading}
            </h2>
            <DistrictMap
              map={map}
              displays={displays}
              label={format(t.map.label, { season: seasonName, date: formatDate(issue_date, t.locale) })}
              selection={query}
              t={t}
            />
          </section>
          <aside className="grid gap-4">
            <TierLegend t={t} />
            <DistrictTable displays={displays} selection={query} t={t} />
          </aside>
        </div>
      </main>
      <Footer forecast={forecast} t={t} />
    </>
  );
}

function ServiceError({ t }: { t: Messages }) {
  return <Shell heading={t.dashboard.heading} t={t}>{t.dashboard.serviceError}</Shell>;
}
