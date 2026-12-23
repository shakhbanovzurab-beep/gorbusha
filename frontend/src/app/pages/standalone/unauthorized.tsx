import { Banknote, Lock } from "lucide-react";
import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { Link, useSearchParams } from "@/lib/navigation";

/** Вошедший человек без кабинета: роли нет или аккаунт ещё ждёт оплаты, которую принимает владелец платформы. */
export function Component() {
  const t = useTranslations("pages");
  const awaitingPayment = useSearchParams().get("reason") === "payment";
  const text = awaitingPayment ? "awaitingPayment" : "unauthorized";
  const Icon = awaitingPayment ? Banknote : Lock;
  return (
    <>
      <PageMeta title={t(`${text}.metaTitle`)} />
      <div className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 py-12 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-md text-center">
          <Icon className="mx-auto size-12 text-primary" aria-hidden="true" />
          <h1 className="mt-4 font-bold text-3xl tracking-tight sm:text-4xl">{t(`${text}.title`)}</h1>
          <p className="mt-4 text-muted-foreground">{t(`${text}.description`)}</p>
          <div className="mt-6">
            <Link
              href="/"
              className="inline-flex items-center rounded-md bg-primary px-4 py-2 font-medium text-primary-foreground text-sm shadow-xs transition-colors hover:bg-primary/90 focus:outline-hidden focus:ring-2 focus:ring-primary focus:ring-offset-2"
              prefetch={false}
            >
              {awaitingPayment ? t("awaitingPayment.recheck") : t("actions.goHome")}
            </Link>
          </div>
        </div>
      </div>
    </>
  );
}
