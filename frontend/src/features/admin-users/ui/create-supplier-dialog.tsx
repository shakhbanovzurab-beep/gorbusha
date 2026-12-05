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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { useCreateSupplier } from "../model/users";

/** The operator's supplier form: email login, password and company; no email code is sent. */
export function CreateSupplierDialog({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <SupplierForm onClose={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

function SupplierForm({ onClose }: { onClose: () => void }) {
  const create = useCreateSupplier();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [company, setCompany] = useState("");
  const [home, setHome] = useState<"ru" | "eu">("ru");

  const valid =
    email.trim().length >= 3 &&
    password.length >= 8 &&
    fullName.trim().length > 0 &&
    company.trim().length > 0;

  const submit = () => {
    create.mutate(
      {
        email: email.trim(),
        password,
        full_name: fullName.trim(),
        company_name: company.trim(),
        home,
      },
      { onSuccess: onClose },
    );
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый поставщик</DialogTitle>
        <DialogDescription>
          Аккаунт создаётся сразу активным. Логин — email; пароль передайте поставщику. Код на почту не
          отправляется.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="flex flex-col gap-1.5">
            <Label htmlFor="supplier-email">Email</Label>
            <Input
              id="supplier-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="supplier@example.ru"
              autoComplete="off"
            />
          </label>
          <label className="flex flex-col gap-1.5">
            <Label htmlFor="supplier-password">Пароль</Label>
            <Input
              id="supplier-password"
              type="text"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Не короче 8 символов"
              autoComplete="new-password"
            />
          </label>
        </div>

        <label className="flex flex-col gap-1.5">
          <Label htmlFor="supplier-name">Контактное лицо</Label>
          <Input
            id="supplier-name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            placeholder="Иван Петров"
            maxLength={80}
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <Label htmlFor="supplier-company">Компания</Label>
          <Input
            id="supplier-company"
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            placeholder="ТехноСнаб"
            maxLength={60}
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <Label>Дом данных</Label>
          <Select value={home} onValueChange={(value) => setHome(value as "ru" | "eu")}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="ru">Россия</SelectItem>
              <SelectItem value="eu">Европа</SelectItem>
            </SelectContent>
          </Select>
        </label>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={create.isPending}>
          Отмена
        </Button>
        <Button type="button" onClick={submit} disabled={!valid || create.isPending}>
          {create.isPending ? "Создаём…" : "Создать поставщика"}
        </Button>
      </DialogFooter>
    </>
  );
}
