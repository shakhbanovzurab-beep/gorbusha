import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { MessengerScreen } from "@/features/messenger/ui/messenger-screen";

export function Component() {
  const t = useTranslations("shell");
  return (
    <>
      <PageMeta title={t("nav.messages")} />
      <MessengerScreen />
    </>
  );
}
