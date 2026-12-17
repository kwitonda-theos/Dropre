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
import { ApiError } from "@/lib/api";
import { findDistrict, loadDistrictPage } from "@/lib/districtPage";
import { briefHref, districtForecast, districtHref, seasonKey, selectionQuery } from "@/lib/forecast";
import { format, formatDate, getMessages, localePath, type Locale, type Messages } from "@/lib/i18n";
import type { District } from "@/types/district";

type Props = {
  params: Promise<{ district: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function districtMetadata(locale: Locale, { params }: Pick<Props, "params">): Promise<Metadata> {
  const t = getMessages(locale);
  try {
    const district = await findDistrict((await params).district);
    return district ? { title: format(t.district.title, { name: district.name }) } : {};
  } catch (error) {
    if (error instanceof ApiError) return {};
    throw error;
  }
}

/** One district's forecast, recent conditions, vulnerability and action. */
export function DistrictScreen({ locale, params, searchParams }: Props & { locale: Locale }) {
  const t = getMessages(locale);
  return (
    <Suspense fallback={<Shell heading={t.district.loadingHeading} t={t}>{t.district.loading}</Shell>}>
      <DistrictView params={params} searchParams={searchParams} t={t} />
    </Suspense>
  );
}

async function DistrictView({ params, searchParams, t }: Props & { t: Messages }) {
  const { locale } = t;
  const data = await loadDistrictPage((await params).district, await searchParams);
  if (data.kind === "unknownDistrict") notFound();
  if (data.kind === "serviceError") {
    return (
      <Shell heading={data.district?.name ?? t.district.loadingHeading} t={t}>
        {t.district.serviceError}
      </Shell>
    );
  }
  const { district } = data;
  if (data.kind === "empty") {
    return (
      <Shell heading={district.name} above={<Breadcrumb district={district} t={t} />} t={t}>
        {t.district.noForecast}
      </Shell>
    );
  }
  if (data.kind === "notFound") {
    return (
      <Shell heading={district.name} above={<Breadcrumb district={district} t={t} />} t={t}>
        {t.district.notFound}{" "}
        <Link href={districtHref(locale, district.name)} className="text-accent underline">
          {t.district.notFoundLink}
        </Link>
      </Shell>
    );
  }

  const { forecast, selection, climate, vulnerability } = data;
  const selected = { season: seasonKey(forecast), issued: forecast.issue_date };
  const seasonName = format(t.seasons[forecast.season], { year: forecast.year });
  const { kind } = districtForecast(district.name, forecast.rows).moderate;

  return (
    <>
      <main className="mx-auto w-full max-w-content flex-1 p-6">
        <Breadcrumb district={district} query={selectionQuery(selected)} t={t} />
        <div className="mb-4 flex flex-wrap items-end gap-6">
          <div className="mr-auto">
            <h1 className="text-[1.75rem] font-semibold">{district.name}</h1>
            <p className="mt-1 text-sm text-muted">
              {format(t.district.subtitle, { season: seasonName, date: formatDate(forecast.issue_date, locale) })}
            </p>
          </div>
          <ForecastSelector
            seasons={selection.seasons}
            issueDates={selection.issueDates}
            season={selected.season}
            issued={selected.issued}
            action={districtHref(locale, district.name)}
            t={t}
          />
          <Link
            href={localePath(locale, `/${selectionQuery(selected)}`)}
            className="rounded border border-accent bg-surface px-4 py-2 text-sm text-accent no-underline print:hidden"
          >
            {t.district.backToMap}
          </Link>
          <Link
            href={briefHref(locale, district.name, selected)}
            className="rounded border border-accent bg-surface px-4 py-2 text-sm text-accent no-underline print:hidden"
          >
            {t.district.briefLink}
          </Link>
        </div>
        <Notice t={t} />
        <div className="grid items-start gap-4 lg:grid-cols-[1.1fr_1fr]">
          <ForecastCard district={district.name} forecast={forecast} t={t} />
          <ActionCard season={forecast.season} kind={kind} t={t} />
        </div>
        <div className="mt-4 grid gap-4">
          <ConditionsCard rows={climate} dataAsOf={forecast.data_as_of} t={t} />
          <VulnerabilityCard rows={vulnerability} season={forecast.season} t={t} />
        </div>
      </main>
      <Footer forecast={forecast} t={t} />
    </>
  );
}

/** A province's name in the page language, or the backend's name when it has none. */
function provinceName(province: string, t: Messages): string {
  return province in t.provinces ? t.provinces[province as keyof typeof t.provinces] : province;
}

function Breadcrumb({ district, query = "", t }: { district: District; query?: string; t: Messages }) {
  return (
    <nav aria-label={t.district.breadcrumb} className="mb-2 text-sm text-muted">
      <Link href={localePath(t.locale, `/${query}`)} className="text-accent underline">
        {t.nav.riskMap}
      </Link>{" "}
      / {provinceName(district.province, t)} / <span aria-current="page">{district.name}</span>
    </nav>
  );
}
