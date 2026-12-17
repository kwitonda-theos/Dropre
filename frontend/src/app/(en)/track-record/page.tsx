import { trackRecordMetadata, TrackRecordScreen } from "@/screens/TrackRecordScreen";

export const metadata = trackRecordMetadata("en");

export default function Page() {
  return <TrackRecordScreen locale="en" />;
}
