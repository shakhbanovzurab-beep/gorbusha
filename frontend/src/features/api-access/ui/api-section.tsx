import { useState } from "react";

import { BookOpen, KeyRound, ScrollText, Send, Webhook } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { ApiAccount } from "../domain/contract";
import { API_PROFILES } from "../domain/profile";
import { ApiOverview } from "./api-overview";
import { DocsTab } from "./docs-tab";
import { KeysTab } from "./keys-tab";
import { LogsTab } from "./logs-tab";
import { TelegramTab } from "./telegram-tab";
import { WebhooksTab } from "./webhooks-tab";

type ApiTab = "keys" | "webhooks" | "telegram" | "logs" | "docs";

/** The supplier works through keys and webhooks; only a shop runs the Telegram showcase. */
const TABS: Record<ApiAccount, readonly ApiTab[]> = {
  supplier: ["keys", "webhooks", "logs", "docs"],
  store: ["keys", "webhooks", "telegram", "logs", "docs"],
};

/** Раздел API в настройках: один экран для поставщика и магазина, но со своими ключами и правами. */
export function ApiSettingsSection({ account }: { account: ApiAccount }) {
  const [tab, setTab] = useState<ApiTab>("keys");
  const profile = API_PROFILES[account];
  const tabs = TABS[account];
  const active = tabs.includes(tab) ? tab : "keys";

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{profile.roleName}</span>
          <Badge variant="secondary" className="font-normal">
            Открытый API
          </Badge>
        </div>
        <p className="text-muted-foreground text-sm">{profile.lead}</p>
      </div>

      <ApiOverview account={account} />

      <Tabs value={active} onValueChange={(value) => setTab(value as ApiTab)}>
        <TabsList variant="line" className="h-auto w-full flex-wrap justify-start gap-x-1 border-b">
          <TabsTrigger value="keys" className="min-h-8 flex-none px-2.5 sm:px-3">
            <KeyRound data-icon="inline-start" />
            Ключи
          </TabsTrigger>
          <TabsTrigger value="webhooks" className="min-h-8 flex-none px-2.5 sm:px-3">
            <Webhook data-icon="inline-start" />
            Вебхуки
          </TabsTrigger>
          {account === "store" ? (
            <TabsTrigger value="telegram" className="min-h-8 flex-none px-2.5 sm:px-3">
              <Send data-icon="inline-start" />
              Telegram
            </TabsTrigger>
          ) : null}
          <TabsTrigger value="logs" className="min-h-8 flex-none px-2.5 sm:px-3">
            <ScrollText data-icon="inline-start" />
            Журнал
          </TabsTrigger>
          <TabsTrigger value="docs" className="min-h-8 flex-none px-2.5 sm:px-3">
            <BookOpen data-icon="inline-start" />
            Документация
          </TabsTrigger>
        </TabsList>

        <TabsContent value="keys" className="pt-3">
          <KeysTab account={account} />
        </TabsContent>
        <TabsContent value="webhooks" className="pt-3">
          <WebhooksTab account={account} />
        </TabsContent>
        {account === "store" ? (
          <TabsContent value="telegram" className="pt-3">
            <TelegramTab account={account} />
          </TabsContent>
        ) : null}
        <TabsContent value="logs" className="pt-3">
          <LogsTab account={account} />
        </TabsContent>
        <TabsContent value="docs" className="pt-3">
          <DocsTab account={account} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
