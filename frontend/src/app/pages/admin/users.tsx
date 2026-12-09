import { PageMeta } from "@/app/root/page-meta";
import { parseAccountKind } from "@/features/admin-users/domain/kind";
import { UsersScreen } from "@/features/admin-users/ui/users-screen";
import { useSearchParams } from "@/lib/navigation";

export function Component() {
  const params = useSearchParams();
  return (
    <>
      <PageMeta title="Пользователи" />
      <UsersScreen query={params.get("q") ?? ""} kind={parseAccountKind(params.get("kind"))} />
    </>
  );
}
