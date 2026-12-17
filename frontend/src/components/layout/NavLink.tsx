"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, type ReactNode } from "react";

interface NavLinkProps {
  href: string;
  children: ReactNode;
}

/** A header link marked as the current page only on its own path. */
export function NavLink(props: NavLinkProps) {
  // The path is known only at request time; until then the link shows unmarked.
  return (
    <Suspense fallback={<StyledLink {...props} current={false} />}>
      <CurrentLink {...props} />
    </Suspense>
  );
}

function CurrentLink(props: NavLinkProps) {
  return <StyledLink {...props} current={usePathname() === props.href} />;
}

function StyledLink({ href, children, current }: NavLinkProps & { current: boolean }) {
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={`border-b-2 py-1 no-underline ${current ? "border-accent text-text" : "border-transparent text-muted hover:text-text"}`}
    >
      {children}
    </Link>
  );
}
