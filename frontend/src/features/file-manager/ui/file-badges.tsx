import type { ReactNode } from "react";

import { Folder } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";

import type { FileItem } from "../domain/contract";
import { LeoBadge } from "./leo-badge";

const hidden = (chunks: ReactNode) => <span className="sr-only">{chunks}</span>;
const userText = (chunks: ReactNode) => (
  <span className="truncate" dir="auto">
    {chunks}
  </span>
);

/** Where a file lives and who else answers from it: its folder and Leo. */
export function FileBadges({
  file,
  folderName,
  className,
}: {
  file: FileItem;
  folderName: string | null;
  className?: string;
}) {
  const t = useTranslations("fileManager");
  return (
    <span className={className}>
      {folderName ? (
        <Badge variant="secondary" className="max-w-40 gap-1">
          <Folder aria-hidden="true" />
          {t.rich("file.inFolder", { folder: folderName, hidden, name: userText })}
        </Badge>
      ) : null}
      <LeoBadge leo={file.leo} />
    </span>
  );
}
