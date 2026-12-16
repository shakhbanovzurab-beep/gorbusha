"use client";

import { useState } from "react";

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
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

import { SALE_STATUS_LABELS, type SaleStatus } from "../domain/sale";

const STATUSES: SaleStatus[] = ["paid", "pending", "refunded"];

/** Bulk status change for the selected sales; a refund carries one shared reason. */
export function SalesBulkDialog({
  open,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onApply: (status: SaleStatus, reason: string) => Promise<boolean>;
}) {
  const [status, setStatus] = useState<SaleStatus>("paid");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  const apply = () => {
    const note = reason.trim();
    if (status === "refunded" && !note) {
      setError("Укажите причину возврата");
      return;
    }
    setError("");
    setPending(true);
    void onApply(status, note).then((saved) => {
      setPending(false);
      if (saved) onOpenChange(false);
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Изменить статус продаж</DialogTitle>
          <DialogDescription>Статус применится ко всем выбранным продажам.</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-3">
          <div className="grid gap-1.5">
            <Label htmlFor="sales-bulk-status">Новый статус</Label>
            <Select value={status} onValueChange={(value) => setStatus(value as SaleStatus)}>
              <SelectTrigger id="sales-bulk-status" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STATUSES.map((option) => (
                  <SelectItem key={option} value={option}>
                    {SALE_STATUS_LABELS[option]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          {status === "refunded" ? (
            <div className="grid gap-1.5">
              <Label htmlFor="sales-bulk-reason">Причина возврата</Label>
              <Textarea
                id="sales-bulk-reason"
                value={reason}
                onChange={(event) => {
                  setReason(event.target.value);
                  setError("");
                }}
                maxLength={300}
                rows={2}
                placeholder="Почему покупатель вернул товар"
              />
              {error ? <p className="text-destructive text-xs">{error}</p> : null}
            </div>
          ) : null}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending}>
            {pending ? "Применяем…" : "Применить"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
