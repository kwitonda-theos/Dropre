import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { ForecastSelector } from "@/components/dashboard/ForecastSelector";
import { ActionCard } from "@/components/district/ActionCard";
import { ConditionsCard } from "@/components/district/ConditionsCard";
import { ForecastCard } from "@/components/district/ForecastCard";
import { VulnerabilityCard } from "@/components/district/VulnerabilityCard";
import { Footer } from "@/components/layout/Footer";
import { Notice } from "@/components/layout/Notice";
import { Shell } from "@/components/layout/Shell";
import { ApiError, getClimate, getForecast, getVulnerability, listDistricts, listForecasts } from "@/lib/api";
import { districtForecast, districtHref, resolveSelection, seasonKey, selectionQuery, single } from "@/lib/forecast";
import { format, formatDate, getMessages } from "@/lib/i18n";
import type { District } from "@/types/district";
import type { Forecast } from "@/types/forecast";

const t = getMessages();

// Enough monthly rows (50 years) to give every month a stable "usual" value.
const CLIMATE_MONTHS = 600;

type Props = PageProps<"/districts/[district]">;

/** The district named in the URL, or undefined when no district has that name. */
async function findDistrict(params: Props["params"]): Promise<District | undefined> {
  const { district } = await params;
  const districts = await listDistricts();
  return districts.find((d) => d.name === district);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  try {
    const district = await findDistrict(params);
    return district ? { title: format(t.district.title, { name: district.name }) } : {};
  } catch (error) {
    if (error instanceof ApiError) return {};
    throw error;
  }
}

export default function DistrictPage({ params, searchParams }: Props) {
  return (
    <Suspense fallback={<Shell heading={t.district.loadingHeading}>{t.district.loading}</Shell>}>
      <DistrictView params={params} searchParams={searchParams} />
    </Suspense>
  );
}

async function DistrictView({ params, searchParams }: Props) {
  let district: District | undefined;
  let summaries;
  try {
    [district, summaries] = await Promise.all([findDistrict(params), listForecasts()]);
  } catch (error) {
    if (error instanceof ApiError) {
      return <Shell heading={t.district.loadingHeading}>{t.district.serviceError}</Shell>;
    }
    throw error;
  }
  if (!district) notFound();

  const query = await searchParams;
  const selection = resolveSelection(summaries, single(query.season), single(query.issued));
  if (selection.kind === "empty") {
    return (
      <Shell heading={district.name} above={<Breadcrumb district={district} />}>
        {t.district.noForecast}
      </Shell>
    );
  }
  if (selection.kind === "notFound") {
    return (
      <Shell heading={district.name} above={<Breadcrumb district={district} />}>
        {t.district.notFound}{" "}
        <Link href={districtHref(district.name)} className="text-accent underline">
          {t.district.notFoundLink}
        </Link>
      </Shell>
    );
  }

  let forecast: Forecast;
  try {
    forecast = await getForecast(selection.summary);
  } catch (error) {
    if (error instanceof ApiError) {
      return <Shell heading={district.name}>{t.district.serviceError}</Shell>;
    }
    throw error;
  }
  // A failed section shows its own message; the forecast still renders.
  const [climate, vulnerability] = await Promise.all([
    sectionData(getClimate(district.name, CLIMATE_MONTHS)),
    sectionData(getVulnerability(district.name)),
  ]);

  const selected = { season: seasonKey(forecast), issued: forecast.issue_date };
  const seasonName = format(t.seasons[forecast.season], { year: forecast.year });
  const { kind } = districtForecast(district.name, forecast.rows).moderate;

  return (
    <>
      <main className="mx-auto w-full max-w-content flex-1 p-6">
        <Breadcrumb district={district} query={selectionQuery(selected)} />
        <div className="mb-4 flex flex-wrap items-end gap-6">
          <div className="mr-auto">
            <h1 className="text-[1.75rem] font-semibold">{district.name}</h1>
            <p className="mt-1 text-sm text-muted">
              {format(t.district.subtitle, { season: seasonName, date: formatDate(forecast.issue_date) })}
            </p>
          </div>
          <ForecastSelector
            seasons={selection.seasons}
            issueDates={selection.issueDates}
            season={selected.season}
            issued={selected.issued}
            action={districtHref(district.name)}
            t={t}
          />
          <Link
            href={`/${selectionQuery(selected)}`}
            className="rounded border border-accent bg-surface px-4 py-2 text-sm text-accent no-underline print:hidden"
          >
            {t.district.backToMap}
          </Link>
        </div>
        <Notice />
        <div className="grid items-start gap-4 lg:grid-cols-[1.1fr_1fr]">
          <ForecastCard district={district.name} forecast={forecast} />
          <ActionCard season={forecast.season} kind={kind} />
        </div>
        <div className="mt-4 grid gap-4">
          <ConditionsCard rows={climate} dataAsOf={forecast.data_as_of} />
          <VulnerabilityCard rows={vulnerability} season={forecast.season} />
        </div>
      </main>
      <Footer forecast={forecast} />
    </>
  );
}

/** A section's data, or undefined when the backend failed to give it. */
async function sectionData<T>(request: Promise<T>): Promise<T | undefined> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof ApiError) return undefined;
    throw error;
  }
}

function Breadcrumb({ district, query = "" }: { district: District; query?: string }) {
  return (
    <nav aria-label={t.district.breadcrumb} className="mb-2 text-sm text-muted">
      <Link href={`/${query}`} className="text-accent underline">
        {t.nav.riskMap}
      </Link>{" "}
      / {district.province} / <span aria-current="page">{district.name}</span>
    </nav>
  );
}
