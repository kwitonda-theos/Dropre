import type { ReactNode } from "react";
import { rootMetadata, RootLayout } from "@/screens/RootLayout";

export const metadata = rootMetadata("en");

export default function Layout({ children }: { children: ReactNode }) {
  return <RootLayout locale="en">{children}</RootLayout>;
}
