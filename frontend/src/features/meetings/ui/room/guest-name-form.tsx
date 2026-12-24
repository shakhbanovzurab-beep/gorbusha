import { useId, useRef } from "react";

import { ArrowRight, UserRound } from "lucide-react";
import { useTranslations } from "use-intl";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { FieldDescription, FieldError, FieldLabel } from "@/components/ui/field-text";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import { initialsOf } from "../../domain/call";
import { GUEST_NAME_MAX, guestName, type JoinProblem } from "../../domain/join";

type GuestNameFormProps = {
  value: string;
  onChange: (value: string) => void;
  problem: JoinProblem | null;
  pending: boolean;
  onSubmit: () => void;
};

/**
 * Имя гостя: так его увидят участники; без аккаунта — только на эту встречу. Кружок сразу показывает инициалы,
 * с которыми человек появится в звонке без камеры.
 */
export function GuestNameForm({ value, onChange, problem, pending, onSubmit }: GuestNameFormProps) {
  const t = useTranslations("meetingRoom");
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const initials = initialsOf(value.trim());
  return (
    <form
      className="flex flex-1 flex-col justify-center gap-6"
      onSubmit={(event) => {
        event.preventDefault();
        if (guestName(value) === null) input.current?.focus();
        else onSubmit();
      }}
    >
      <div className="flex flex-col items-center gap-4 text-center">
        <Avatar aria-hidden="true" className="size-16 text-xl">
          <AvatarFallback className="font-medium">
            {initials || <UserRound className="size-6 text-muted-foreground" />}
          </AvatarFallback>
        </Avatar>
        <h1 id="join-title" className="text-balance font-semibold text-3xl tracking-tight">
          {t("join.nameTitle")}
        </h1>
      </div>
      <Field data-invalid={problem !== null || undefined}>
        <FieldLabel htmlFor={id} className="sr-only">
          {t("join.nameLabel")}
        </FieldLabel>
        <Input
          ref={input}
          id={id}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={t("join.nameLabel")}
          maxLength={GUEST_NAME_MAX}
          autoComplete="name"
          dir="auto"
          aria-invalid={problem !== null || undefined}
          aria-describedby={`${id}-hint`}
          className="h-12 rounded-full px-5 text-center"
          required
        />
        <FieldDescription id={`${id}-hint`} className="text-balance text-center">
          {t("join.nameHint")}
        </FieldDescription>
        {problem ? <FieldError className="text-center">{t(`problems.${problem}.title`)}</FieldError> : null}
      </Field>
      <Button type="submit" size="lg" className="h-12 w-full rounded-full text-sm" disabled={pending}>
        {pending ? <Spinner data-icon="inline-start" /> : null}
        {t("join.continue")}
        {pending ? null : <ArrowRight data-icon="inline-end" className="size-4 rtl:-scale-x-100" />}
      </Button>
    </form>
  );
}
