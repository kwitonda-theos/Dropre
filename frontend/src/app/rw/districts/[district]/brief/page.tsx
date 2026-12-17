import { briefMetadata, BriefScreen } from "@/screens/BriefScreen";

type Props = PageProps<"/rw/districts/[district]/brief">;

export function generateMetadata({ params }: Props) {
  return briefMetadata("rw", { params });
}

export default function Page({ params, searchParams }: Props) {
  return <BriefScreen locale="rw" params={params} searchParams={searchParams} />;
}
