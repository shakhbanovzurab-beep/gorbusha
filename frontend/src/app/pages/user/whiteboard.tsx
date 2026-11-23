import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { WhiteboardEditor } from "@/features/whiteboards/ui/whiteboard-editor";

export function Component() {
  const t = useTranslations("whiteboards");
  return (
    <>
      <PageMeta title={t("title")} />
      <WhiteboardEditor />
    </>
  );
}
