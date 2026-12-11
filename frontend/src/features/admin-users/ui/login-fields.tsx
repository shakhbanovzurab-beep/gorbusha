"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/** Email-логин и пароль, которые администратор выдаёт владельцу аккаунта. */
export function LoginFields({
  email,
  password,
  onEmail,
  onPassword,
}: {
  email: string;
  password: string;
  onEmail: (value: string) => void;
  onPassword: (value: string) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="account-email">Email</Label>
        <Input
          id="account-email"
          type="email"
          value={email}
          onChange={(event) => onEmail(event.target.value)}
          placeholder="owner@example.ru"
          autoComplete="off"
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="account-password">Пароль</Label>
        <Input
          id="account-password"
          type="text"
          value={password}
          onChange={(event) => onPassword(event.target.value)}
          placeholder="Не короче 8 символов"
          autoComplete="new-password"
        />
      </div>
    </div>
  );
}
