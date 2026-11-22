import { useLoaderData } from "react-router";
import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { ConsentPanel } from "@/features/identity/ui/consent-panel";
import { PasswordLoginPanel } from "@/features/identity/ui/password-login-panel";

import type { LoginEntry } from "./login-loader";

export function Component() {
  const t = useTranslations("identity");
  const entry = useLoaderData<LoginEntry>();

  if (entry.kind === "consent") {
    return (
      <>
        <PageMeta title={t("social.consentMetaTitle")} />
        <ConsentPanel ticket={entry.ticket} via={entry.provider} />
      </>
    );
  }

  return (
    <>
      <PageMeta title={t("signIn.metaTitle")} />
      <PasswordLoginPanel next={entry.next ?? null} />
    </>
  );
}
