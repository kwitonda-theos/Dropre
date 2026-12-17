"use client";

/** Opens the browser's print dialog, where the brief can also be saved as PDF. */
export function PrintButton({ label }: { label: string }) {
  return (
    <button
      type="button"
      onClick={() => window.print()}
      className="rounded border border-accent bg-accent px-4 py-2 text-sm text-accent-ink"
    >
      {label}
    </button>
  );
}
