import { HomeScreen } from "@/screens/HomeScreen";

export default function Page({ searchParams }: PageProps<"/rw">) {
  return <HomeScreen locale="rw" searchParams={searchParams} />;
}
