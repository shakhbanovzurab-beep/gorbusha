"use client";

import { useState, useTransition } from "react";

import { cn } from "cn";
import { Building2, Store } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { portalHomeOf } from "@/features/identity/domain/portal-role";
import { loadPortalAccess } from "@/features/identity/model/portal-session";
import { useRouter } from "@/lib/navigation";

import type { AccountKind } from "../domain/contract";
import { createAccount } from "../model/onboarding-actions";

const KINDS: { id: AccountKind; icon: typeof Building2 }[] = [
  { id: "supplier", icon: Building2 },
  { id: "store", icon: Store },
];

/** The first screen of a person without an account: choose the side and name the company. */
export function OnboardingScreen() {
  const t = useTranslations("onboarding");
  const router = useRouter();
  const [kind, setKind] = useState<AccountKind>("supplier");
  const [name, setName] = useState("");
  const [pending, startTransition] = useTransition();

  const submit = () =>
    startTransition(async () => {
      try {
        await createAccount({ kind, name: name.trim(), seats: 2 });
        const access = await loadPortalAccess(true);
        router.replace(portalHomeOf(access?.roles ?? [kind], null));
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

      <div className="grid gap-3 sm:grid-cols-2">
        {KINDS.map(({ id, icon: Icon }) => (
          <button
            key={id}
            type="button"
            onClick={() => setKind(id)}
            className={cn(
              "flex flex-col items-start gap-2 rounded-xl border p-4 text-start transition-colors hover:bg-muted/40",
              kind === id && "border-primary bg-primary/5",
            )}
          >
            <Icon className="size-5" aria-hidden="true" />
            <span className="font-medium">{id === "supplier" ? t("kind.supplier") : t("kind.store")}</span>
            <span className="text-muted-foreground text-sm">
              {id === "supplier" ? t("kind.supplierHint") : t("kind.storeHint")}
            </span>
          </button>
        ))}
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
