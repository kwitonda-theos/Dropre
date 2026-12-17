import type { ReactNode } from "react";

/** A titled card on the district page. */
export function Card({ id, heading, children, className = "" }: { id: string; heading: string; children: ReactNode; className?: string }) {
  return (
    <section
      aria-labelledby={id}
      className={`rounded border border-border bg-surface p-5 shadow-card break-inside-avoid ${className}`}
    >
      <h2 id={id} className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">
        {heading}
      </h2>
      {children}
    </section>
  );
}
