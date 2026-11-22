import { PageMeta } from "@/app/root/page-meta";
import { parseMeetingsView } from "@/features/meetings/domain/meeting";
import { MeetingsScreen } from "@/features/meetings/ui/meetings-screen";
import { useSearchParams } from "@/lib/navigation";

export function Component() {
  const view = parseMeetingsView(useSearchParams().get("view"));
  return (
    <>
      <PageMeta title="Встречи" />
      <MeetingsScreen
        view={view}
        sharedIn={null}
        basePath="/store/meetings"
        calendarHref="/store/calendar"
        scope="store"
      />
    </>
  );
}
