import { Badge } from "@/components/ui/badge";

import type { AccountKind } from "../domain/contract";
import { ACCOUNT_KIND_LABELS } from "../domain/kind";

const STYLE: Record<AccountKind, string> = {
  supplier: "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-300",
  store:
    "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300",
};

export function AccountKindBadge({ kind }: { kind: AccountKind | undefined }) {
  if (!kind) return <Badge variant="outline">Аккаунт</Badge>;
  return (
    <Badge variant="outline" className={STYLE[kind]}>
      {ACCOUNT_KIND_LABELS[kind]}
    </Badge>
  );
}
