"use client";

import { useDeferredValue, useState } from "react";

import { useQueryClient } from "@tanstack/react-query";
import { Flag } from "lucide-react";

import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";

import type { ComplaintDetail, ComplaintFilter, ComplaintPage, TargetFilter } from "../domain/complaint";
import { useComplaint, useComplaintsPage } from "../model/use-complaints";
import { ComplaintDetailView } from "./complaint-detail";
import { ComplaintList } from "./complaint-list";

const pageKey = (status: ComplaintFilter, target: TargetFilter, query: string) =>
  ["admin", "complaints", status, target, query] as const;

export function ComplaintsScreen() {
  const client = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [status, setStatus] = useState<ComplaintFilter>("new");
  const [target, setTarget] = useState<TargetFilter>("all");
  const [typed, setTyped] = useState("");
  const query = useDeferredValue(typed);
  const list = useComplaintsPage(status, target, query);
  const detail = useComplaint(selected);
  const changed = (next: ComplaintDetail) => {
    client.setQueryData(["admin", "complaint", next.complaint.id], next);
    client.setQueryData<ComplaintPage>(pageKey(status, target, query), (page) =>
      page ? { ...page, items: page.items.map((row) => (row.id === next.complaint.id ? next.complaint : row)) } : page,
    );
    void client.invalidateQueries({ queryKey: ["admin", "complaints"] });
  };

  return (
    <div data-content-padding="false">
      <h1 className="sr-only">Жалобы</h1>
      <div className="grid h-[calc(100dvh-var(--dashboard-header-height))] min-h-0 grid-cols-1 overflow-hidden md:grid-cols-[22rem_minmax(0,1fr)]">
        <ComplaintList
          page={list.data}
          loading={list.isLoading}
          selected={selected}
          status={status}
          target={target}
          query={typed}
          onStatus={setStatus}
          onTarget={setTarget}
          onQuery={setTyped}
          onSelect={setSelected}
          className={selected !== null ? "max-md:hidden" : undefined}
        />
        <div className={`min-h-0 min-w-0 bg-muted/20 ${selected === null ? "max-md:hidden" : ""}`}>
          {selected === null ? (
            <Empty className="m-auto">
              <EmptyHeader>
                <EmptyMedia variant="icon">
                  <Flag />
                </EmptyMedia>
                <EmptyTitle>Выберите жалобу</EmptyTitle>
                <EmptyDescription>
                  Здесь появятся детали, доказательства, история жалоб на объект и действия администратора.
                </EmptyDescription>
              </EmptyHeader>
            </Empty>
          ) : (
            <ComplaintDetailView
              detail={detail.data}
              loading={detail.isLoading}
              error={detail.isError}
              onOpenComplaint={setSelected}
              onChanged={changed}
              onBack={() => setSelected(null)}
            />
          )}
        </div>
      </div>
    </div>
  );
}
