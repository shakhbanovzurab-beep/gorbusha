"use client";

import { useRef, useState, useTransition } from "react";

import { cn } from "cn";
import { Camera } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/ui/spinner";
import type { Me } from "@/features/identity/domain/session";
import { getInitials } from "@/lib/utils";

import { useAccount, useAccountAvatarActions } from "../../model/account";
import { removeAvatar, uploadAvatar } from "../../model/account-actions";

/** The account's avatar: pick or drop any image; it's cropped and scaled before upload. */
export function AvatarEditor({ me, role }: { me: Me; role: "supplier" | "store" | null }) {
  const t = useTranslations("settings");
  const common = useTranslations("common");
  const locale = useLocale();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isOver, setIsOver] = useState(false);
  const [pending, startTransition] = useTransition();
  const account = useAccount(role);
  const actions = useAccountAvatarActions(role);
  const busy = pending || actions.upload.isPending || actions.remove.isPending;
  const avatarUrl = role === null ? me.avatar_url : (account.data?.avatar_url ?? null);
  const name = role === null ? me.full_name : (account.data?.name ?? me.full_name);

  const upload = (file: File | undefined) => {
    if (!file) return;
    if (role === null) startTransition(() => uploadAvatar(file, t, locale));
    else actions.upload.mutate(file);
  };

  const remove = () => {
    if (role === null) startTransition(() => removeAvatar(t));
    else actions.remove.mutate();
  };

  return (
    <div className="flex items-center gap-4">
      <button
        type="button"
        aria-label={t("avatar.change")}
        onClick={() => inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault();
          setIsOver(true);
        }}
        onDragLeave={() => setIsOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setIsOver(false);
          upload(event.dataTransfer.files[0]);
        }}
        className={cn(
          "group relative size-16 shrink-0 cursor-pointer rounded-xl focus-visible:outline-2 focus-visible:outline-ring focus-visible:outline-offset-2",
          isOver && "ring-2 ring-primary ring-offset-2",
        )}
      >
        <Avatar className="size-16 rounded-xl">
          {avatarUrl ? <AvatarImage src={avatarUrl} alt="" className="object-cover" /> : null}
          <AvatarFallback className="rounded-xl text-lg">{getInitials(name || "?")}</AvatarFallback>
        </Avatar>
        <span
          className={cn(
            "absolute inset-0 grid place-items-center rounded-xl bg-black/50 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100",
            (busy || isOver) && "opacity-100",
          )}
          aria-hidden="true"
        >
          {busy ? <Spinner className="size-5" /> : <Camera className="size-5" />}
        </span>
      </button>
      <div className="flex min-w-0 flex-col gap-2">
        <div className="flex min-w-0 flex-col">
          <span dir="auto" className="truncate font-medium">
            {name}
          </span>
          <span className="text-muted-foreground text-xs">{t("avatar.hint")}</span>
        </div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={busy} onClick={() => inputRef.current?.click()}>
            {t("avatar.upload")}
          </Button>
          {avatarUrl ? (
            <Button size="sm" variant="ghost" disabled={busy} onClick={remove}>
              {common("actions.remove")}
            </Button>
          ) : null}
        </div>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          upload(event.currentTarget.files?.[0]);
          event.currentTarget.value = "";
        }}
      />
    </div>
  );
}
