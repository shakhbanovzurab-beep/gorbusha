"use client";

import { useState, useTransition } from "react";

import { Store } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { portalHomeOf } from "@/features/identity/domain/portal-role";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { useRouter } from "@/lib/navigation";

import { createAccount } from "../model/onboarding-actions";

/** The first screen of a person without an account: name the shop and open it. */
export function OnboardingScreen() {
  const t = useTranslations("onboarding");
  const router = useRouter();
  const [name, setName] = useState("");
  const [pending, startTransition] = useTransition();

  const submit = () =>
    startTransition(async () => {
      try {
        await createAccount({ kind: "store", name: name.trim(), seats: 2 });
        const access = await loadPortalAccess(true);
        router.replace(portalHomeOf(access?.roles ?? ["store"], null));
      } catch {
        toast.error(t("failed"));
      }
    });

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 py-10">
      <header className="flex flex-col gap-2">
        <h1 className="font-semibold text-2xl tracking-tight">{t("title")}</h1>
        <p className="text-muted-foreground text-sm">{t("subtitle")}</p>
      </header>

      <div className="flex items-start gap-3 rounded-xl border bg-card p-4">
        <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-muted">
          <Store className="size-5" aria-hidden="true" />
        </span>
        <div className="flex flex-col gap-1">
          <span className="font-medium">{t("kind.store")}</span>
          <span className="text-muted-foreground text-sm">{t("kind.storeHint")}</span>
        </div>
      </div>

      <label htmlFor="company-name" className="flex flex-col gap-2">
        <span className="font-medium text-sm">{t("name")}</span>
        <Input
          id="company-name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder={t("namePlaceholder")}
          maxLength={60}
          autoFocus
        />
      </label>

      <p className="rounded-xl border bg-muted/40 px-4 py-3 text-muted-foreground text-sm">{t("mailbox")}</p>

      <Button disabled={pending || name.trim().length === 0} onClick={submit}>
        {pending ? t("creating") : t("create")}
      </Button>
    </div>
  );
}
