import { PageMeta } from "@/app/root/page-meta";
import { Kanban } from "@/features/kanban/ui/kanban";
import { useSearchParams } from "@/lib/navigation";

export function Component() {
  const board = useSearchParams().get("board") ?? "board-store";
  return (
    <>
      <PageMeta title="Канбан" />
      <Kanban boardId={board} />
    </>
  );
}
