"use client";

import { ArrowLeft, ExternalLink, FileText, Flag, UserRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Link } from "@/lib/navigation";

import type { ComplaintDetail, ComplaintRow } from "../domain/complaint";
import { reasonLabel, TARGETS } from "../domain/labels";
import { ComplaintActions } from "./complaint-actions";
import { ComplaintDetailAside } from "./complaint-detail-aside";
import { moment, size } from "./complaint-format";
import { ComplaintHistory } from "./complaint-history";
import { ComplaintStatusBadge } from "./status-badge";

function HistoryRow({ row, onOpen }: { row: ComplaintRow; onOpen: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(row.id)}
      className="flex items-center justify-between gap-2 rounded-md px-2 py-1.5 text-start text-sm hover:bg-muted"
    >
      <span className="min-w-0">
        <span className="font-medium">{row.reference}</span>
        <span className="block truncate text-muted-foreground text-xs">
          {reasonLabel(row.reason)} · {moment(row.created_at)}
        </span>
      </span>
      <ComplaintStatusBadge status={row.status} />
    </button>
  );
}

export function ComplaintDetailView({
  detail,
  loading,
  error,
  onOpenComplaint,
  onChanged,
  onBack,
}: {
  detail: ComplaintDetail | undefined;
  loading: boolean;
  error: boolean;
  onOpenComplaint: (id: string) => void;
  onChanged: (next: ComplaintDetail) => void;
  onBack: () => void;
}) {
  if (loading || !detail) {
    return error ? (
      <div className="m-auto text-muted-foreground text-sm">Не удалось загрузить жалобу.</div>
    ) : (
      <div className="flex flex-col gap-3 p-5">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-56 w-full" />
      </div>
    );
  }
  const item = detail.complaint;
  return (
    <div className="flex min-h-0 flex-col overflow-y-auto">
      <header className="flex flex-col gap-3 border-b p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="-ms-2 shrink-0 md:hidden"
              aria-label="К списку жалоб"
              onClick={onBack}
            >
              <ArrowLeft />
            </Button>
            <Flag className="size-5 shrink-0 text-muted-foreground" />
            <h2 className="break-all font-semibold text-lg sm:text-xl">{item.reference}</h2>
            <ComplaintStatusBadge status={item.status} />
          </div>
          <span className="text-muted-foreground text-sm">{moment(item.created_at)}</span>
        </div>
        <p className="text-muted-foreground text-sm">
          {TARGETS[item.target_type] ?? item.target_type} · {reasonLabel(item.reason)}
        </p>
      </header>

      <div className="grid gap-5 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <section className="grid gap-4 rounded-lg border p-4 sm:grid-cols-2">
            <div className="flex min-w-0 gap-2">
              <UserRound className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <p className="text-muted-foreground text-xs">Заявитель</p>
                <p className="truncate font-medium" dir="auto">
                  {item.reporter_name || "Без имени"}
                </p>
                <Link
                  href={`/admin/users/${item.submitted_by}`}
                  className="inline-flex items-center gap-1 text-primary text-xs hover:underline"
                >
                  {item.submitted_by} <ExternalLink className="size-3" />
                </Link>
              </div>
            </div>
            <div className="min-w-0">
              <p className="text-muted-foreground text-xs">На кого пожаловались</p>
              <p className="truncate font-medium" dir="auto">
                {item.target_name}
              </p>
              <p className="truncate text-muted-foreground text-xs">
                {TARGETS[item.target_type]} · {item.target_id}
              </p>
              {detail.target_status ? <p className="mt-1 text-xs">Статус аккаунта: {detail.target_status}</p> : null}
              {detail.target_owner_id ? (
                <Link
                  href={`/admin/users/${detail.target_owner_id}`}
                  className="inline-flex items-center gap-1 text-primary text-xs hover:underline"
                >
                  Профиль владельца <ExternalLink className="size-3" />
                </Link>
              ) : null}
            </div>
          </section>

          <section className="flex flex-col gap-2">
            <h3 className="font-medium text-sm">Описание</h3>
            <p className="whitespace-pre-wrap break-words rounded-lg border bg-muted/20 p-4 text-sm" dir="auto">
              {item.description}
            </p>
          </section>

          <section className="flex flex-col gap-2">
            <h3 className="font-medium text-sm">Доказательства</h3>
            {item.attachments.length === 0 ? (
              <p className="text-muted-foreground text-sm">Файлов нет.</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {item.attachments.map((file) => (
                  <li key={file.id}>
                    <a
                      href={file.url ?? "#"}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm hover:bg-muted"
                    >
                      <FileText className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1 truncate">{file.name}</span>
                      <span className="text-muted-foreground text-xs">{size(file.size_bytes)}</span>
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <ComplaintHistory events={detail.events} />

          <section className="flex flex-col gap-2">
            <h3 className="font-medium text-sm">Другие жалобы на этот объект</h3>
            {detail.target_history.length === 0 ? (
              <p className="text-muted-foreground text-sm">Повторных жалоб нет.</p>
            ) : (
              <div className="flex flex-col gap-1">
                {detail.target_history.map((row) => (
                  <HistoryRow key={row.id} row={row} onOpen={onOpenComplaint} />
                ))}
              </div>
            )}
          </section>

          <ComplaintActions key={item.id} detail={detail} onChanged={onChanged} />
        </div>

        <ComplaintDetailAside detail={detail} />
      </div>
    </div>
  );
}
