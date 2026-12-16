import { useState } from "react";

import { Bot, ExternalLink, Pause, Play, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

import type { ApiAccount, TelegramStatus } from "../domain/contract";
import { minutesAgo } from "../domain/format";
import { API_PROFILES, eventsFor } from "../domain/profile";
import { showActionError, useApiAccessActions, useTelegram } from "../model/use-api-access";
import { ConfirmAction } from "./confirm-action";
import { ShopBotSettingsPanel } from "./shop-bot-settings";
import { TelegramConnectForm } from "./telegram-connect-form";

const STATUS: Record<TelegramStatus, { label: string; tone: string }> = {
  disconnected: { label: "Не подключён", tone: "border-muted-foreground/30 text-muted-foreground" },
  active: { label: "Работает", tone: "border-emerald-300/60 text-emerald-700 dark:text-emerald-400" },
  paused: { label: "На паузе", tone: "border-amber-300/60 text-amber-700 dark:text-amber-400" },
};

const COMMANDS: Record<ApiAccount, string> = {
  supplier: "/start, /price, /stock, /orders",
  store: "/start, /orders, /sale",
};

function Connected({ account, onDisconnect }: { account: ApiAccount; onDisconnect: () => void }) {
  const connection = useTelegram(account).data;
  const actions = useApiAccessActions(account, showActionError);
  if (!connection) return null;
  const tone = STATUS[connection.status];

  return (
    <div className="flex flex-col gap-4 rounded-xl border p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="flex size-10 items-center justify-center rounded-full bg-muted">
            <Bot className="size-5" aria-hidden="true" />
          </span>
          <div className="flex flex-col gap-1">
            <span className="flex items-center gap-2 font-medium text-sm">
              @{connection.botUsername}
              <span className={`rounded-md border px-1.5 py-0.5 text-xs ${tone.tone}`}>{tone.label}</span>
            </span>
            <span className="text-muted-foreground text-xs">
              Чат {connection.chatId} · {connection.mode === "webhook" ? "вебхук" : "опрос"}
              {connection.lastUpdateAt ? ` · обновлён ${minutesAgo(connection.lastUpdateAt)}` : ""}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => actions.pauseTelegram.mutate(connection.status === "active")}
          >
            {connection.status === "active" ? <Pause /> : <Play />}
            {connection.status === "active" ? "Пауза" : "Продолжить"}
          </Button>
          <Button type="button" variant="ghost" size="icon-sm" aria-label="Отключить Telegram" onClick={onDisconnect}>
            <Trash2 />
          </Button>
        </div>
      </div>

      <dl className="grid gap-3 rounded-lg bg-muted/30 p-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-muted-foreground text-xs">Адрес вебхука</dt>
          <dd className="truncate font-mono text-xs">{connection.webhookUrl}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground text-xs">Секрет вебхука</dt>
          <dd className="font-mono text-xs">{connection.webhookSecretPrefix ?? "—"}</dd>
        </div>
      </dl>

      <div className="flex flex-wrap gap-1">
        {connection.events.map((event) => (
          <Badge key={event} variant="secondary" className="font-normal text-xs">
            {eventsFor(account).find((item) => item.event === event)?.label ?? event}
          </Badge>
        ))}
      </div>
      <p className="flex items-center gap-1.5 text-muted-foreground text-xs">
        <ExternalLink className="size-3.5" aria-hidden="true" />
        Команды бота: {COMMANDS[account]}
      </p>
    </div>
  );
}

/** Telegram-бот как канал интеграции: подключение, пауза, отключение и список событий. */
export function TelegramTab({ account }: { account: ApiAccount }) {
  const connection = useTelegram(account);
  const actions = useApiAccessActions(account, showActionError);
  const [confirming, setConfirming] = useState(false);
  const profile = API_PROFILES[account];

  if (connection.isPending) return <Skeleton className="h-40 w-full" />;
  if (connection.isError || !connection.data)
    return <p className="text-muted-foreground text-sm">Не удалось получить состояние бота.</p>;
  if (connection.data.status !== "disconnected")
    return (
      <>
        <div className="flex flex-col gap-4">
          <Connected account={account} onDisconnect={() => setConfirming(true)} />
          <ShopBotSettingsPanel
            account={account}
            defaultManagerChat={connection.data.chatId}
            botUsername={connection.data.botUsername}
          />
        </div>
        <ConfirmAction
          open={confirming}
          title="Отключить Telegram?"
          description="Бот перестанет присылать события и принимать команды. Подключить его можно снова в любой момент."
          confirmLabel="Отключить"
          onClose={() => setConfirming(false)}
          onConfirm={() => {
            setConfirming(false);
            actions.disconnectTelegram.mutate();
          }}
        />
      </>
    );

  return (
    <div className="flex flex-col gap-4">
      <p className="text-muted-foreground text-sm">{profile.telegramLead}</p>
      <ol className="flex flex-col gap-1.5 text-sm">
        {profile.telegramSteps.map((step, index) => (
          <li key={step} className="flex gap-2">
            <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground text-xs">
              {index + 1}
            </span>
            {step}
          </li>
        ))}
      </ol>
      <TelegramConnectForm account={account} onDone={() => void connection.refetch()} />
    </div>
  );
}
