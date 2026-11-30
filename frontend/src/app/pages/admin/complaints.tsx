import { PageMeta } from "@/app/root/page-meta";
import { ComplaintsScreen } from "@/features/admin-complaints/ui/complaints-screen";

export function Component() {
  return (
    <>
      <PageMeta title="Жалобы" />
      <ComplaintsScreen />
    </>
  );
}
