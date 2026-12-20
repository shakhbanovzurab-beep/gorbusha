"use client";

import { useState } from "react";

import { Ban, Bell, Info, MessageSquare, ShieldAlert, Unlock } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { apiErrorDescription } from "@/lib/api/error-description";

import type { ComplaintDetail, ComplaintStatus, HistoryKind, SanctionKind } from "../domain/complaint";
import { STATUS_LABELS, STATUSES } from "../domain/labels";
import { complaintsActions } from "../model/use-complaints";

type DialogKind = HistoryKind | SanctionKind;

const DIALOGS: Record<DialogKind, { title: string; label: string; submit: string }> = {
  comment: { title: "Внутренний комментарий", label: "Комментарий для администраторов", submit: "Сохранить" },
  request_info: { title: "Запросить информацию", label: "Что нужно уточнить у заявителя", submit: "Запросить" },
  warning: { title: "Предупредить нарушителя", label: "Текст предупреждения", submit: "Предупредить" },
  restrict: { title: "Временно ограничить", label: "Причина ограничения", submit: "Ограничить" },
  block: { title: "Заблокировать", label: "Причина блокировки", submit: "Заблокировать" },
  unblock: { title: "Разблокировать", label: "Основание", submit: "Разблокировать" },
};

export function ComplaintActions({
  detail,
  onChanged,
}: {
  detail: ComplaintDetail;
  onChanged: (next: ComplaintDetail) => void;
}) {
  const complaint = detail.complaint;
  const [status, setStatus] = useState<ComplaintStatus>(complaint.status as ComplaintStatus);
  const [resolution, setResolution] = useState(complaint.resolution);
  const [dialog, setDialog] = useState<DialogKind | null>(null);
  const [body, setBody] = useState("");
  const [saving, setSaving] = useState(false);

  const run = (request: Promise<ComplaintDetail>, success: string) => {
    setSaving(true);
    void request.then(
      (next) => {
        setSaving(false);
        setDialog(null);
        setBody("");
        onChanged(next);
        toast.success(success);
      },
      (error: unknown) => {
        setSaving(false);
        toast.error("Не удалось выполнить действие", { description: apiErrorDescription(error) });
      },
    );
  };
  const saveStatus = () => run(complaintsActions.status(complaint.id, status, resolution), "Статус изменён");
  const submitDialog = () => {
    if (!dialog || !body.trim()) return;
    const request =
      dialog === "comment" || dialog === "request_info" || dialog === "warning"
        ? complaintsActions.history(complaint.id, dialog, body)
        : complaintsActions.sanction(complaint.id, dialog, body);
    run(request, DIALOGS[dialog].submit);
  };
  const open = (kind: DialogKind) => {
    setDialog(kind);
    setBody("");
  };

  return (
    <div className="flex flex-col gap-4">
      <section className="flex flex-col gap-2 rounded-lg border p-3">
        <h3 className="font-medium text-sm">Решение</h3>
        <div className="flex flex-col gap-2 sm:flex-row">
          <NativeSelect
            className="w-full sm:w-48"
            value={status}
            onChange={(event) => setStatus(event.target.value as ComplaintStatus)}
          >
            {STATUSES.map((value) => (
              <NativeSelectOption key={value} value={value}>
                {STATUS_LABELS[value]}
              </NativeSelectOption>
            ))}
          </NativeSelect>
          <Button type="button" className="w-full sm:w-auto" disabled={saving} onClick={saveStatus}>
            Сменить статус
          </Button>
        </div>
        <Textarea
          rows={3}
          value={resolution}
          onChange={(event) => setResolution(event.target.value)}
          placeholder="Итог рассмотрения: что подтвердилось и что сделано."
          aria-label="Итог рассмотрения"
        />
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="font-medium text-sm">Действия</h3>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" size="sm" onClick={() => open("comment")}>
            <MessageSquare /> Комментарий
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => open("request_info")}>
            <Info /> Запросить информацию
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => open("warning")}>
            <Bell /> Предупредить
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => open("restrict")}>
            <ShieldAlert /> Ограничить
          </Button>
          <Button type="button" variant="destructive" size="sm" onClick={() => open("block")}>
            <Ban /> Заблокировать
          </Button>
          <Button type="button" variant="outline" size="sm" onClick={() => open("unblock")}>
            <Unlock /> Разблокировать
          </Button>
        </div>
      </section>

      <Dialog
        open={dialog !== null}
        onOpenChange={(next) => {
          if (!next) setDialog(null);
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{dialog ? DIALOGS[dialog].title : ""}</DialogTitle>
            <DialogDescription>
              {complaint.reference} · {complaint.target_name}
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="complaint-action-body">{dialog ? DIALOGS[dialog].label : ""}</Label>
            <Textarea
              id="complaint-action-body"
              rows={5}
              value={body}
              onChange={(event) => setBody(event.target.value)}
              placeholder="Это увидят администраторы; заявитель и нарушитель получат уведомление, где это предусмотрено."
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setDialog(null)}>
              Отмена
            </Button>
            <Button type="button" disabled={saving || !body.trim()} onClick={submitDialog}>
              {dialog ? DIALOGS[dialog].submit : "Выполнить"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
