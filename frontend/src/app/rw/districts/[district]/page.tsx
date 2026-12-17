import { districtMetadata, DistrictScreen } from "@/screens/DistrictScreen";

type Props = PageProps<"/rw/districts/[district]">;

export function generateMetadata({ params }: Props) {
  return districtMetadata("rw", { params });
}

export default function Page({ params, searchParams }: Props) {
  return <DistrictScreen locale="rw" params={params} searchParams={searchParams} />;
}
