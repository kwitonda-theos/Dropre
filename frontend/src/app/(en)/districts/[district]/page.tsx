import { districtMetadata, DistrictScreen } from "@/screens/DistrictScreen";

type Props = PageProps<"/districts/[district]">;

export function generateMetadata({ params }: Props) {
  return districtMetadata("en", { params });
}

export default function Page({ params, searchParams }: Props) {
  return <DistrictScreen locale="en" params={params} searchParams={searchParams} />;
}
