import type { ReactNode } from "react";
import { rootMetadata, RootLayout } from "@/screens/RootLayout";

export const metadata = rootMetadata("rw");

export default function Layout({ children }: { children: ReactNode }) {
  return <RootLayout locale="rw">{children}</RootLayout>;
}
