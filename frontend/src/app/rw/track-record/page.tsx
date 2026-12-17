import { trackRecordMetadata, TrackRecordScreen } from "@/screens/TrackRecordScreen";

export const metadata = trackRecordMetadata("rw");

export default function Page() {
  return <TrackRecordScreen locale="rw" />;
}
