"use client";

import { useRef, useState } from "react";

import { FileText, Flag, Paperclip, X } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { apiErrorDescription } from "@/lib/api/error-description";

import { COMPLAINT_REASONS, type ComplaintReason } from "../domain/reason";
import { submitComplaint } from "../model/submit-complaint";

const MAX_FILES = 5;
const MAX_FILE_BYTES = 10 * 1024 * 1024;
const MAX_TOTAL_BYTES = 25 * 1024 * 1024;

const human = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} МБ` : `${Math.max(1, Math.ceil(bytes / 1024))} КБ`;
const totalOf = (files: File[]) => files.reduce((sum, file) => sum + file.size, 0);

/** The «Пожаловаться» button and its form for one supplier or store. */
export function ComplaintButton({
  targetType,
  targetId,
  targetName,
  variant = "outline",
  className,
}: {
  targetType: "supplier" | "store";
  targetId: string;
  targetName: string;
  variant?: "outline" | "ghost" | "secondary";
  className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<ComplaintReason>("fraud");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sending, setSending] = useState(false);
  const total = totalOf(files);

  const add = (list: FileList | null) => {
    const next = [...files];
    for (const file of Array.from(list ?? [])) {
      if (next.some((item) => item.name === file.name && item.size === file.size && item.lastModified === file.lastModified)) continue;
      if (next.length >= MAX_FILES) {
        toast.error(`Можно приложить не больше ${MAX_FILES} файлов.`);
        break;
      }
      if (file.size > MAX_FILE_BYTES) {
        toast.error(`Файл «${file.name}» больше 10 МБ.`);
        continue;
      }
      if (totalOf(next) + file.size > MAX_TOTAL_BYTES) {
        toast.error("Общий размер доказательств не должен превышать 25 МБ.");
        continue;
      }
      next.push(file);
    }
    setFiles(next);
    if (input.current) input.current.value = "";
  };
  const submit = () => {
    if (!description.trim() || sending) return;
    if (files.length > MAX_FILES || total > MAX_TOTAL_BYTES || files.some((file) => file.size > MAX_FILE_BYTES)) {
      toast.error("Проверьте доказательства: до 5 файлов, каждый до 10 МБ, всего до 25 МБ.");
      return;
    }
    setSending(true);
    void submitComplaint({ targetType, targetId, reason, description, files }).then(
      () => {
        setOpen(false);
        setDescription("");
        setFiles([]);
        setSending(false);
        toast.success("Жалоба отправлена", {
          description: "Мы проверим её и сообщим о решении на вашу почту.",
        });
      },
      (error: unknown) => {
        setSending(false);
        toast.error("Не удалось отправить жалобу", { description: apiErrorDescription(error) });
      },
    );
  };

  return (
    <>
      <Button type="button" variant={variant} className={className} onClick={() => setOpen(true)}>
        <Flag />
        Пожаловаться
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>Жалоба на {targetType === "supplier" ? "поставщика" : "магазин"}</DialogTitle>
            <DialogDescription>{targetName}</DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="complaint-reason">Причина жалобы</Label>
              <NativeSelect
                id="complaint-reason"
                className="w-full"
                value={reason}
                onChange={(event) => setReason(event.target.value as ComplaintReason)}
              >
                {COMPLAINT_REASONS.map((item) => (
                  <NativeSelectOption key={item.value} value={item.value}>
                    {item.label}
                  </NativeSelectOption>
                ))}
              </NativeSelect>
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="complaint-description">Что произошло</Label>
              <Textarea
                id="complaint-description"
                rows={4}
                maxLength={5000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Опишите ситуацию, даты и номера заказов — так проверка будет быстрее."
              />
            </div>
            <div className="flex flex-col gap-2 rounded-lg border border-dashed p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <Label>Доказательства</Label>
                  <p className="text-muted-foreground text-xs">
                    До {MAX_FILES} файлов, каждый до 10 МБ, всего до 25 МБ.
                  </p>
                </div>
                <Button type="button" size="sm" variant="outline" onClick={() => input.current?.click()}>
                  <Paperclip />
                  Выбрать файлы
                </Button>
                <input
                  ref={input}
                  type="file"
                  className="hidden"
                  multiple
                  accept="image/*,.pdf,.txt,.doc,.docx,.xls,.xlsx"
                  onChange={(event) => add(event.target.files)}
                />
              </div>
              {files.length > 0 ? (
                <ul className="flex flex-col gap-1.5">
                  {files.map((file) => (
                    <li key={`${file.name}-${file.size}-${file.lastModified}`} className="flex items-center gap-2 rounded-md bg-muted/60 px-2.5 py-1.5 text-sm">
                      <FileText className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1 truncate" dir="auto">{file.name}</span>
                      <span className="shrink-0 text-muted-foreground text-xs tabular-nums">{human(file.size)}</span>
                      <Button
                        type="button"
                        size="icon-sm"
                        variant="ghost"
                        aria-label={`Убрать ${file.name}`}
                        onClick={() => setFiles((current) => current.filter((item) => item !== file))}
                      >
                        <X />
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : null}
              {files.length > 0 ? (
                <p className="text-muted-foreground text-xs tabular-nums">
                  {files.length} из {MAX_FILES} · {human(total)}
                </p>
              ) : null}
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Отмена
            </Button>
            <Button type="button" disabled={sending || !description.trim()} onClick={submit}>
              {sending ? "Отправка…" : "Отправить жалобу"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
