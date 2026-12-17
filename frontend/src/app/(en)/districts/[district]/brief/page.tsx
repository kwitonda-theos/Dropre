import { briefMetadata, BriefScreen } from "@/screens/BriefScreen";

type Props = PageProps<"/districts/[district]/brief">;

export function generateMetadata({ params }: Props) {
  return briefMetadata("en", { params });
}

export default function Page({ params, searchParams }: Props) {
  return <BriefScreen locale="en" params={params} searchParams={searchParams} />;
}
