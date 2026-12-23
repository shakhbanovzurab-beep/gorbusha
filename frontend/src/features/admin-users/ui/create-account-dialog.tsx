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
import { Switch } from "@/components/ui/switch";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

import type { AccountDraft } from "../domain/contract";
import { mailboxNameProblem } from "../domain/mailbox";
import { useOpenAccount } from "../model/users";
import { LoginFields } from "./login-fields";
import { MailboxField } from "./mailbox-field";

type Kind = AccountDraft["kind"];

/** The admin's form: a supplier or a store, its email login, password and company; no email code is sent. */
export function CreateAccountDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <AccountForm onClose={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  );
}

function AccountForm({ onClose }: { onClose: () => void }) {
  const create = useOpenAccount();
  const [kind, setKind] = useState<Kind>("store");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [company, setCompany] = useState("");
  const [awaitingPayment, setAwaitingPayment] = useState(false);
  const [mailbox, setMailbox] = useState("");

  const valid =
    email.trim().length >= 3 &&
    password.length >= 8 &&
    fullName.trim().length > 0 &&
    company.trim().length > 0 &&
    mailboxNameProblem(mailbox) === null;

  const submit = () => {
    create.mutate(
      {
        kind,
        email: email.trim(),
        password,
        full_name: fullName.trim(),
        company_name: company.trim(),
        awaiting_payment: kind === "store" && awaitingPayment,
        mailbox: mailbox === "" ? null : mailbox,
      },
      { onSuccess: onClose },
    );
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle>Новый аккаунт</DialogTitle>
        <DialogDescription>
          Логин — email; пароль передайте владельцу. Код на почту не отправляется, самостоятельной регистрации нет.
        </DialogDescription>
      </DialogHeader>

      <div className="flex flex-col gap-4">
        <ToggleGroup
          type="single"
          variant="outline"
          value={kind}
          onValueChange={(next) => (next ? setKind(next as Kind) : undefined)}
          aria-label="Вид аккаунта"
        >
          <ToggleGroupItem value="store">Магазин</ToggleGroupItem>
          <ToggleGroupItem value="supplier">Поставщик</ToggleGroupItem>
        </ToggleGroup>

        <LoginFields email={email} password={password} onEmail={setEmail} onPassword={setPassword} />

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="account-name">Контактное лицо</Label>
          <Input
            id="account-name"
            value={fullName}
            onChange={(event) => setFullName(event.target.value)}
            placeholder="Иван Петров"
            maxLength={80}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <Label htmlFor="account-company">Компания</Label>
          <Input
            id="account-company"
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            placeholder={kind === "store" ? "ТехноМир" : "ТехноСнаб"}
            maxLength={60}
          />
        </div>

        <MailboxField value={mailbox} onChange={setMailbox} />

        {kind === "store" ? (
          <div className="flex items-start justify-between gap-4">
            <Label htmlFor="account-payment" className="flex flex-col items-start gap-1">
              Ожидает оплаты
              <span className="font-normal text-muted-foreground text-sm">
                Аккаунт не работает, пока вы не примете оплату и не нажмёте «Оплата получена» в его карточке.
              </span>
            </Label>
            <Switch id="account-payment" checked={awaitingPayment} onCheckedChange={setAwaitingPayment} />
          </div>
        ) : null}
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={create.isPending}>
          Отмена
        </Button>
        <Button type="button" onClick={submit} disabled={!valid || create.isPending}>
          {create.isPending ? "Создаём…" : "Создать аккаунт"}
        </Button>
      </DialogFooter>
    </>
  );
}
