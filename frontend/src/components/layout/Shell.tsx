import type { ReactNode } from "react";
import type { Messages } from "@/lib/i18n";
import { Footer } from "./Footer";
import { Notice } from "./Notice";

/** Page frame for the states with no forecast to show: loading, empty, not found, error. */
export function Shell({
  heading,
  above,
  children,
  t,
}: {
  heading: string;
  above?: ReactNode;
  children: ReactNode;
  t: Messages;
}) {
  return (
    <>
      <main className="mx-auto w-full max-w-content flex-1 p-6">
        {above}
        <h1 className="mb-4 text-[1.75rem] font-semibold">{heading}</h1>
        <Notice t={t} />
        <p role="status" className="rounded border border-border bg-surface p-4 shadow-card">
          {children}
        </p>
      </main>
      <Footer t={t} />
    </>
  );
}
