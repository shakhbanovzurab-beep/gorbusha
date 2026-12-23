"use client";

import { useState } from "react";

import { cn } from "cn";
import { Trash2 } from "lucide-react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

import { SALE_STATUS_LABELS, type SaleStatus, type StoreSale } from "../domain/sale";
import { SALE_STATUS_LOOK } from "./sale-status-look";

const STATUSES: SaleStatus[] = ["paid", "pending", "refunded"];

/** Changes the status of a sale, records a refund reason and deletes a mistaken record. */
export function SaleStatusActions({
  sale,
  onStatusChange,
  onDelete,
}: {
  sale: StoreSale;
  onStatusChange: (status: SaleStatus, reason: string) => Promise<boolean>;
  onDelete: () => Promise<boolean>;
}) {
  const [refunding, setRefunding] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const change = async (status: SaleStatus) => {
    if (busy) return;
    setRefunding(false);
    setReason("");
    setReasonError("");
    setBusy(true);
    await onStatusChange(status, "").finally(() => setBusy(false));
  };

  const openRefund = () => {
    setReasonError("");
    setReason(sale.statusReason ?? "");
    setRefunding(true);
  };

  /** Нажатие на действующий статус ничего не меняет, а у возврата открывает его причину. */
  const choose = (status: SaleStatus) => {
    if (status === "refunded") openRefund();
    else if (status !== sale.status) void change(status);
    else setRefunding(false);
  };

  const refund = async () => {
    const note = reason.trim();
    if (!note) {
      setReasonError("Укажите причину возврата");
      return;
    }
    setBusy(true);
    const saved = await onStatusChange("refunded", note).finally(() => setBusy(false));
    if (saved) {
      setRefunding(false);
      setReasonError("");
    }
  };

  const remove = async () => {
    if (busy) return;
    setBusy(true);
    const removed = await onDelete().finally(() => setBusy(false));
    if (removed) setConfirming(false);
  };

  return (
    <section className="flex flex-col gap-3 rounded-xl border bg-muted/20 p-3">
      <div className="flex flex-col gap-1">
        <h3 className="font-medium text-sm">Статус продажи</h3>
        <p className="text-muted-foreground text-xs">
          Возврат и ожидание оплаты не входят в выручку. У возврата сохраняется причина.
        </p>
      </div>

      {/* На телефоне значок стоит над подписью: «Ожидает оплаты» помещается в треть экрана. */}
      <div className="grid grid-cols-3 gap-2">
        {STATUSES.map((status) => {
          const { icon: Icon, tone } = SALE_STATUS_LOOK[status];
          const current = sale.status === status;
          return (
            <Button
              key={status}
              type="button"
              variant="outline"
              aria-pressed={current}
              disabled={busy}
              className={cn(
                "h-auto min-w-0 flex-col gap-1.5 whitespace-normal rounded-xl px-1 py-2.5 text-xs leading-tight sm:flex-row sm:text-sm",
                current && tone,
              )}
              onClick={() => choose(status)}
            >
              <Icon aria-hidden="true" />
              {SALE_STATUS_LABELS[status]}
            </Button>
          );
        })}
      </div>

      {sale.status === "refunded" && sale.statusReason ? (
        <p className="rounded-md bg-background px-2.5 py-2 text-sm">
          <span className="text-muted-foreground">Причина возврата: </span>
          {sale.statusReason}
        </p>
      ) : null}

      {refunding ? (
        <div className="flex flex-col gap-2 rounded-lg border bg-background p-2.5">
          <Textarea
            value={reason}
            onChange={(event) => {
              setReason(event.target.value);
              setReasonError("");
            }}
            placeholder="Почему покупатель вернул товар"
            aria-label="Причина возврата"
            maxLength={300}
            rows={2}
          />
          {reasonError ? <p className="text-destructive text-xs">{reasonError}</p> : null}
          <div className="flex justify-end gap-2">
            <Button type="button" size="sm" variant="ghost" onClick={() => setRefunding(false)}>
              Отмена
            </Button>
            <Button type="button" size="sm" disabled={busy} onClick={() => void refund()}>
              Оформить возврат
            </Button>
          </div>
        </div>
      ) : null}

      <div className="flex flex-col gap-3 border-t pt-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-muted-foreground text-xs">Удаление уберёт продажу из выручки и аналитики.</p>
        <AlertDialog open={confirming} onOpenChange={setConfirming}>
          <AlertDialogTrigger asChild>
            <Button type="button" size="sm" variant="outline" className="text-destructive hover:text-destructive">
              <Trash2 data-icon="inline-start" />
              Удалить продажу
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Удалить продажу {sale.number}?</AlertDialogTitle>
              <AlertDialogDescription>
                Она исчезнет из списка, выручки и аналитики. Действие необратимо.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={busy}>Отмена</AlertDialogCancel>
              <AlertDialogAction
                variant="destructive"
                disabled={busy}
                onClick={(event) => {
                  event.preventDefault();
                  void remove();
                }}
              >
                Удалить
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </section>
  );
}
