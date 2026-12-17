import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { BriefHeadline } from "@/components/brief/BriefHeadline";
import { KeyFacts } from "@/components/brief/KeyFacts";
import { PrintButton } from "@/components/brief/PrintButton";
import { Shell } from "@/components/layout/Shell";
import { ApiError } from "@/lib/api";
import { findDistrict, loadDistrictPage } from "@/lib/districtPage";
import { briefHref, districtForecast, districtHref, seasonKey } from "@/lib/forecast";
import { format, formatDate, getMessages, type Locale, type Messages } from "@/lib/i18n";

type Props = {
  params: Promise<{ district: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function briefMetadata(locale: Locale, { params }: Pick<Props, "params">): Promise<Metadata> {
  const b = getMessages(locale).brief;
  try {
    const district = await findDistrict((await params).district);
    return district ? { title: format(b.title, { name: district.name }) } : {};
  } catch (error) {
    if (error instanceof ApiError) return {};
    throw error;
  }
}

/** A district's printable one-page brief. */
export function BriefScreen({ locale, params, searchParams }: Props & { locale: Locale }) {
  const t = getMessages(locale);
  return (
    <Suspense fallback={<Shell heading={t.district.loadingHeading} t={t}>{t.district.loading}</Shell>}>
      <BriefView params={params} searchParams={searchParams} t={t} />
    </Suspense>
  );
}

async function BriefView({ params, searchParams, t }: Props & { t: Messages }) {
  const { brief: b, locale } = t;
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
  const backLink = (
    <p className="mb-2 text-sm">
      <Link href={districtHref(locale, district.name)} className="text-accent underline">
        {b.backToDistrict}
      </Link>
    </p>
  );
  if (data.kind === "empty") {
    return (
      <Shell heading={district.name} above={backLink} t={t}>
        {t.district.noForecast}
      </Shell>
    );
  }
  if (data.kind === "notFound") {
    return (
      <Shell heading={district.name} above={backLink} t={t}>
        {t.district.notFound}{" "}
        <Link href={briefHref(locale, district.name)} className="text-accent underline">
          {b.notFoundLink}
        </Link>
      </Shell>
    );
  }

  const { forecast, climate, vulnerability } = data;
  const selected = { season: seasonKey(forecast), issued: forecast.issue_date };
  const { kind } = districtForecast(district.name, forecast.rows).moderate;
  const action = kind === "noData" ? undefined : t.actions[forecast.season][kind];

  return (
    <main className="mx-auto w-full max-w-[210mm] flex-1 px-4 py-6 print:max-w-none print:p-0">
      <nav aria-label={b.toolbar} className="mb-4 flex items-center gap-4 text-sm print:hidden">
        <Link href={districtHref(locale, district.name, selected)} className="text-accent underline">
          {b.backToDistrict}
        </Link>
        <span className="ml-auto">
          <PrintButton label={b.print} />
        </span>
      </nav>

      {/* One A4 sheet. Tier and notice colours print as on screen. */}
      <article className="flex flex-col gap-4 bg-surface p-[12mm] text-sm shadow-card [-webkit-print-color-adjust:exact] [print-color-adjust:exact] print:p-0 print:shadow-none">
        <header className="flex items-start justify-between gap-4 border-b-2 border-text pb-3">
          <div>
            <h1 className="text-xl font-semibold">{district.name}</h1>
            <p className="text-muted">
              {format(b.heading, { season: format(t.seasons[forecast.season], { year: forecast.year }) })}
            </p>
          </div>
          <p className="text-right font-bold text-accent">
            {t.nav.brand}
            <small className="block font-normal text-muted">
              {format(t.footer.issued, { date: formatDate(forecast.issue_date, locale) })}
            </small>
          </p>
        </header>

        <p className="rounded-sm border border-notice-border bg-notice-bg px-3 py-2">
          <strong>{t.notice.strong}</strong> {t.notice.rest}
        </p>

        <BriefHeadline district={district.name} forecast={forecast} t={t} />

        <div className="grid grid-cols-2 gap-5">
          <section aria-labelledby="brief-action-heading">
            <h2
              id="brief-action-heading"
              className="mb-2 border-b border-border pb-1 text-sm font-semibold uppercase tracking-wide text-muted"
            >
              {t.action.heading}
            </h2>
            {action ? (
              <>
                <p className="mb-1 font-semibold">{action.headline}</p>
                <ul className="list-disc pl-5">
                  {action.items.map((item) => (
                    <li key={item} className="mb-1">
                      {item}
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-xs text-muted">{t.action.draft}</p>
              </>
            ) : (
              <p>{t.action.noData}</p>
            )}
          </section>
          <KeyFacts
            climate={climate}
            vulnerability={vulnerability}
            dataAsOf={forecast.data_as_of}
            season={forecast.season}
            t={t}
          />
        </div>

        <section aria-labelledby="brief-how-heading">
          <h2
            id="brief-how-heading"
            className="mb-2 border-b border-border pb-1 text-sm font-semibold uppercase tracking-wide text-muted"
          >
            {b.howHeading}
          </h2>
          <p className="mb-1">{b.howDrought}</p>
          <p>{b.howTiers}</p>
        </section>

        <footer className="mt-2 flex flex-wrap justify-between gap-4 border-t border-border pt-2 text-xs text-muted">
          <span>{format(t.footer.dataTo, { date: formatDate(forecast.data_as_of, locale) })}</span>
          <span>{format(t.footer.model, { version: forecast.model_version })}</span>
          <span>{b.approvedBy}</span>
        </footer>
      </article>
    </main>
  );
}
