"use client";

import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { OnboardingScreen } from "@/features/onboarding/ui/onboarding-screen";

export function Component() {
  const t = useTranslations("onboarding");
  return (
    <>
      <PageMeta title={t("title")} />
      <OnboardingScreen />
    </>
  );
}
