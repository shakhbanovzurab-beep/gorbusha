import { useLoaderData } from "react-router";
import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { PasswordLoginPanel } from "@/features/identity/ui/password-login-panel";

import type { LoginEntry } from "./login-loader";

export function Component() {
  const t = useTranslations("identity");
  const entry = useLoaderData<LoginEntry>();

  return (
    <>
      <PageMeta title={t("signIn.metaTitle")} />
      <PasswordLoginPanel next={entry.next ?? null} />
    </>
  );
}
