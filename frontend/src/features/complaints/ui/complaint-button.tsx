"use client";

import { useState } from "react";

import { Flag } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { apiErrorDescription } from "@/lib/api/error-description";

import { submitComplaint } from "../model/submit-complaint";
import { COMPLAINT_REASONS, type ComplaintReason } from "../domain/reason";

const MAX_FILES = 5;
const MAX_BYTES = 10 * 1024 * 1024;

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
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<ComplaintReason>("fraud");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [sending, setSending] = useState(false);

  const pick = (list: FileList | null) => {
    const next = Array.from(list ?? []);
    const bad = next.find((file) => file.size > MAX_BYTES);
    if (bad) {
      toast.error(`Файл «${bad.name}» больше 10 МБ.`);
      return;
    }
    setFiles(next.slice(0, MAX_FILES));
  };
  const submit = () => {
    if (!description.trim() || sending) return;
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
                rows={5}
                maxLength={5000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Опишите ситуацию, даты и номера заказов — так проверка будет быстрее."
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="complaint-files">Доказательства</Label>
              <Input
                id="complaint-files"
                type="file"
                multiple
                accept="image/*,.pdf,.txt,.doc,.docx,.xls,.xlsx"
                onChange={(event) => pick(event.target.files)}
              />
              <p className="text-muted-foreground text-xs">
                До {MAX_FILES} файлов, каждый не больше 10 МБ. Скриншоты, фото или документы.
              </p>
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
