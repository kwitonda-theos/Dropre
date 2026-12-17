import { notFound } from "next/navigation";

// Any other path is unknown: show this language's not-found page.
export default function Page() {
  notFound();
}
