"use client";

import { BellRing, Send } from "lucide-react";
import { useTranslations } from "use-intl";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Item, ItemContent, ItemDescription, ItemFooter, ItemMedia, ItemTitle } from "@/components/ui/item";
import { Spinner } from "@/components/ui/spinner";

import type { PushBrowserController } from "./use-push-browser";

/**
 * Push включён на этом устройстве. Главное действие — проверка, оно справа последним, как основная
 * кнопка диалога; «Отключить» рядом, тише. Подсказка говорит, чего ждать от теста и где искать причину.
 */
export function PushSubscribedCard({ push }: { push: PushBrowserController }) {
  const t = useTranslations("settingsNotifications");
  const busy = push.busy !== null;
  return (
    <Item variant="outline" className="items-start gap-4 p-4">
      <ItemMedia className="size-9 rounded-full bg-primary/10 text-primary">
        <BellRing className="size-4" aria-hidden="true" />
      </ItemMedia>
      <ItemContent className="gap-1.5">
        <ItemTitle className="flex-wrap">
          {t("states.subscribed.title")}
          <Badge variant="secondary">{t("states.subscribed.badge")}</Badge>
        </ItemTitle>
        <ItemDescription className="line-clamp-none">{t("states.subscribed.description")}</ItemDescription>
        <p className="text-muted-foreground text-xs">{t("states.subscribed.testHint")}</p>
      </ItemContent>
      <ItemFooter className="flex-col-reverse items-stretch sm:flex-row sm:items-center sm:justify-end">
        <Button size="sm" variant="ghost" disabled={busy} onClick={push.disable}>
          {push.busy === "disable" ? <Spinner data-icon="inline-start" /> : null}
          {t("states.subscribed.disable")}
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={push.test}>
          {push.busy === "test" ? <Spinner data-icon="inline-start" /> : <Send data-icon="inline-start" />}
          {t("states.subscribed.test")}
        </Button>
      </ItemFooter>
    </Item>
  );
}
