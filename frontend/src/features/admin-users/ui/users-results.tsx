"use client";

import { SearchX, UserSearch as UserSearchIcon } from "lucide-react";

import { LoadError } from "@/components/feedback";
import { Button } from "@/components/ui/button";
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import { errorMessage } from "@/lib/errors";

import type { AdminUser } from "../domain/contract";
import { type AccountKindFilter, kindLabel } from "../domain/kind";
import type { UserSearch } from "../domain/search";
import { useUserSearch } from "../model/users";
import { useDisplayZone } from "./use-display-zone";
import { UsersTable } from "./users-table";

function Hint({ title, description, icon }: { title: string; description: string; icon: React.ReactNode }) {
  return (
    <Empty className="border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">{icon}</EmptyMedia>
        <EmptyTitle>{title}</EmptyTitle>
        <EmptyDescription>{description}</EmptyDescription>
      </EmptyHeader>
    </Empty>
  );
}

function Summary({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex flex-col gap-0.5 min-w-0 rounded-xl border bg-card px-3 py-2.5 sm:px-4 sm:py-3">
      <span className="truncate text-muted-foreground text-xs">{label}</span>
      <span className="font-semibold text-xl tracking-tight tabular-nums sm:text-2xl">{value}</span>
    </div>
  );
}

/** The split by side of the platform, shown only for the whole directory, not for a search. */
function UsersSummary({ users }: { users: AdminUser[] }) {
  return (
    <div className="grid grid-cols-3 gap-2 sm:gap-3">
      <Summary label="Всего" value={users.length} />
      <Summary label="Поставщики" value={users.filter((user) => user.account_kind === "supplier").length} />
      <Summary label="Магазины" value={users.filter((user) => user.account_kind === "store").length} />
    </div>
  );
}

/** Why the list is empty: either the search found nobody or the kind filter hid every account. */
function EmptyUsersHint({ noMatches }: { noMatches: boolean }) {
  if (noMatches)
    return (
      <Hint icon={<SearchX />} title="Никого не нашли" description="Проверьте написание или поищите по компании." />
    );
  return (
    <Hint
      icon={<SearchX />}
      title="Нет аккаунтов этого типа"
      description="Среди найденных аккаунтов нет поставщиков или магазинов — переключите фильтр."
    />
  );
}

function LoadingState() {
  return (
    <div className="flex flex-col gap-2" aria-busy="true">
      <span className="sr-only" role="status">
        Загрузка аккаунтов…
      </span>
      <Skeleton className="h-24" />
      <Skeleton className="h-10" />
      <Skeleton className="h-10" />
      <Skeleton className="h-10" />
    </div>
  );
}

/** The directory or search results; every account says whether it is a supplier or a shop. */
export function UsersResults({
  search,
  typed,
  kind,
}: {
  search: UserSearch | null;
  typed: boolean;
  kind: AccountKindFilter;
}) {
  const found = useUserSearch(search, search === null && !typed);
  const shown = useDisplayZone();

  if (search === null && typed)
    return (
      <Hint
        icon={<UserSearchIcon />}
        title="Уточните запрос"
        description="Почту — целиком, имя или компанию — от двух букв."
      />
    );
  if (found.isPending) return <LoadingState />;
  if (found.isError)
    return (
      <LoadError
        title="Не удалось загрузить аккаунты"
        message={errorMessage(found.error) ?? "Сервер не ответил."}
        onRetry={() => void found.refetch()}
        retryLabel="Повторить"
      />
    );

  const users = kind === "all" ? found.users : found.users.filter((user) => user.account_kind === kind);

  if (users.length === 0) return <EmptyUsersHint noMatches={found.users.length === 0} />;

  return (
    <div className="flex flex-col gap-3">
      {typed ? null : <UsersSummary users={found.users} />}
      <UsersTable users={users} shown={shown} />
      {found.hasNextPage ? (
        <Button
          variant="outline"
          size="sm"
          className="self-center"
          disabled={found.isFetchingNextPage}
          onClick={() => void found.fetchNextPage()}
        >
          {found.isFetchingNextPage ? <Spinner data-icon="inline-start" /> : null}
          Показать ещё
        </Button>
      ) : null}
      <p className="text-muted-foreground text-xs">
        {kind === "all" ? "Все поставщики и магазины платформы." : `${kindLabel(kind)}: ${users.length} аккаунтов.`}
      </p>
    </div>
  );
}
