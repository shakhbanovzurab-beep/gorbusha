import { useState } from "react";

import { BookOpen, KeyRound, ScrollText, Send, ShoppingBag, Webhook } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import type { ApiAccount } from "../domain/contract";
import { API_PROFILES } from "../domain/profile";
import { ApiOverview } from "./api-overview";
import { DocsTab } from "./docs-tab";
import { KeysTab } from "./keys-tab";
import { LogsTab } from "./logs-tab";
import { ShopOrdersTab } from "./shop-orders-tab";
import { TelegramTab } from "./telegram-tab";
import { WebhooksTab } from "./webhooks-tab";

type ApiTab = "keys" | "webhooks" | "telegram" | "orders" | "logs" | "docs";

/** Раздел API в настройках: один экран для поставщика и магазина, но со своими ключами и правами. */
export function ApiSettingsSection({ account }: { account: ApiAccount }) {
  const [tab, setTab] = useState<ApiTab>("keys");
  const profile = API_PROFILES[account];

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

      <Tabs value={tab} onValueChange={(value) => setTab(value as ApiTab)}>
        <TabsList variant="line" className="w-full justify-start overflow-x-auto">
          <TabsTrigger value="keys">
            <KeyRound data-icon="inline-start" />
            Ключи
          </TabsTrigger>
          <TabsTrigger value="webhooks">
            <Webhook data-icon="inline-start" />
            Вебхуки
          </TabsTrigger>
          <TabsTrigger value="telegram">
            <Send data-icon="inline-start" />
            Telegram
          </TabsTrigger>
          <TabsTrigger value="orders">
            <ShoppingBag data-icon="inline-start" />
            Заявки
          </TabsTrigger>
          <TabsTrigger value="logs">
            <ScrollText data-icon="inline-start" />
            Журнал
          </TabsTrigger>
          <TabsTrigger value="docs">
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
        <TabsContent value="telegram" className="pt-3">
          <TelegramTab account={account} />
        </TabsContent>
        <TabsContent value="orders" className="pt-3">
          <ShopOrdersTab account={account} />
        </TabsContent>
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
