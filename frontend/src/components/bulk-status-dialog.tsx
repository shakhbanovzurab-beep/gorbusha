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

export interface BulkStatusOption {
  value: string;
  label: string;
}

/** Picks one status to apply to the selected rows; rows the rules forbid are skipped. */
export function BulkStatusDialog({
  open,
  title,
  description,
  options,
  onOpenChange,
  onApply,
}: {
  open: boolean;
  title: string;
  description: string;
  options: BulkStatusOption[];
  onOpenChange: (open: boolean) => void;
  onApply: (status: string) => Promise<boolean>;
}) {
  const [status, setStatus] = useState(options[0]?.value ?? "");
  const [pending, setPending] = useState(false);

  const apply = () => {
    if (!status) return;
    setPending(true);
    void onApply(status).then((saved) => {
      setPending(false);
      if (saved) onOpenChange(false);
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <div className="grid gap-1.5">
          <Label htmlFor="bulk-status">Новый статус</Label>
          <Select value={status} onValueChange={setStatus}>
            <SelectTrigger id="bulk-status" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {options.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)} disabled={pending}>
            Отмена
          </Button>
          <Button type="button" onClick={apply} disabled={pending || !status}>
            {pending ? "Применяем…" : "Применить"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
