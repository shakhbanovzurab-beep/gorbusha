"use client";

import { useState } from "react";

import { Plus, Search } from "lucide-react";

import { SegmentedTrack } from "@/components/segmented-control";
import { segmentedItemClass } from "@/components/segmented-item";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Link, useRouter } from "@/lib/navigation";

import { ACCOUNT_KIND_FILTERS, type AccountKindFilter } from "../domain/kind";
import { userSearchOf } from "../domain/search";
import { CreateAccountDialog } from "./create-account-dialog";
import { UsersResults } from "./users-results";

/**
 * Accounts for the administrator: suppliers and shops in one directory, a type filter and a search by email,
 * name or company. The query and the filter live in the address, so "back" returns to the same slice.
 */
export function UsersScreen({ query, kind }: { query: string; kind: AccountKindFilter }) {
  const router = useRouter();
  const search = userSearchOf(query);
  const [creating, setCreating] = useState(false);

  const hrefFor = (next: AccountKindFilter) => {
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (next !== "all") params.set("kind", next);
    const suffix = params.toString();
    return `/admin/users${suffix ? `?${suffix}` : ""}`;
  };

  function submit(form: FormData) {
    const text = String(form.get("q") ?? "").trim();
    const params = new URLSearchParams();
    if (text) params.set("q", text);
    if (kind !== "all") params.set("kind", kind);
    const suffix = params.toString();
    router.replace(`/admin/users${suffix ? `?${suffix}` : ""}`);
  }

  return (
    <Card>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SegmentedTrack label="Тип аккаунта">
            {ACCOUNT_KIND_FILTERS.map((filter) => (
              <Link
                key={filter.key}
                href={hrefFor(filter.key)}
                aria-current={kind === filter.key ? "page" : undefined}
                data-slot="segmented-item"
                className={segmentedItemClass(kind === filter.key)}
              >
                {filter.label}
              </Link>
            ))}
          </SegmentedTrack>
          <Button type="button" size="sm" onClick={() => setCreating(true)}>
            <Plus />
            Добавить аккаунт
          </Button>
        </div>

        <search className="max-w-xl">
          <form action={submit}>
            {kind !== "all" ? <input type="hidden" name="kind" value={kind} /> : null}
            <InputGroup>
              <InputGroupAddon>
                <Search aria-hidden="true" />
              </InputGroupAddon>
              <InputGroupInput
                key={query}
                name="q"
                type="search"
                defaultValue={query}
                aria-label="Имя, компания или почта"
                placeholder="Иван, ТехноМир или ivan@example.ru"
                autoComplete="off"
                spellCheck={false}
                maxLength={254}
              />
            </InputGroup>
          </form>
        </search>
        <UsersResults search={search} typed={query.trim().length > 0} kind={kind} />
      </CardContent>
      <CreateAccountDialog open={creating} onOpenChange={setCreating} />
    </Card>
  );
}
