"use client";

import { useState } from "react";

import { KeyRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import { useAssignPassword } from "../model/users";

/** Самостоятельного восстановления пароля нет: забытый пароль заменяет администратор (ADR 0095). */
export function AssignPasswordDialog({ userId }: { userId: string }) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <KeyRound aria-hidden="true" />
          Выдать пароль
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <PasswordForm userId={userId} onClose={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function PasswordForm({ userId, onClose }: { userId: string; onClose: () => void }) {
  const assign = useAssignPassword(userId);
  const [password, setPassword] = useState("");

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый пароль</DialogTitle>
        <DialogDescription>
          Старый пароль перестанет действовать, все сессии человека закроются. Передайте новый пароль владельцу.
        </DialogDescription>
      </DialogHeader>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="assign-password">Пароль</Label>
        <Input
          id="assign-password"
          type="text"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Не короче 8 символов"
          autoComplete="new-password"
        />
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={assign.isPending}>
          Отмена
        </Button>
        <Button
          type="button"
          onClick={() => assign.mutate(password, { onSuccess: onClose })}
          disabled={password.length < 8 || assign.isPending}
        >
          {assign.isPending ? "Сохраняем…" : "Выдать пароль"}
        </Button>
      </DialogFooter>
    </>
  );
}
