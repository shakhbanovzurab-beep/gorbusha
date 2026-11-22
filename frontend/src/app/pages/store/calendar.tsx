import { PageMeta } from "@/app/root/page-meta";
import { Calendar } from "@/features/calendar/ui/calendar";

export function Component() {
  return (
    <>
      <PageMeta title="Календарь" />
      <Calendar />
    </>
  );
}
