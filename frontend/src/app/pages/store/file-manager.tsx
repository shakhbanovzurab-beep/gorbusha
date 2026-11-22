import { PageMeta } from "@/app/root/page-meta";
import type { FileManagerView } from "@/features/file-manager/domain/files";
import { AllFilesView } from "@/features/file-manager/ui/all-files-view";
import { useSearchParams } from "@/lib/navigation";

export function Component() {
  const view: FileManagerView = useSearchParams().get("view") === "list" ? "list" : "grid";
  return (
    <>
      <PageMeta title="Файлы" description="Файлы магазина: документы, накладные и материалы для витрины." />
      <AllFilesView view={view} />
    </>
  );
}
