import { HomeScreen } from "@/screens/HomeScreen";

export default function Page({ searchParams }: PageProps<"/">) {
  return <HomeScreen locale="en" searchParams={searchParams} />;
}
