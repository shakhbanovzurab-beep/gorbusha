import { Boxes, Coins, FileText, HardDrive } from "lucide-react";

import { StatCards } from "@/components/stat-cards";
import { compactMoney, integer } from "@/features/store-portal/domain/format";

import type { EcosystemReport } from "../model/ecosystem-types";

const COMPACT = new Intl.NumberFormat("ru-RU", { notation: "compact" });
const gib = (bytes: number) => `${(bytes / 1024 ** 3).toFixed(1)} ГиБ`;
const tokens = (value: number) => COMPACT.format(value);
const usd = (value: number) => `$${value.toFixed(2)}`;

/** Leo's spend and the file storage the platform carries. */
export function LeoStorageCards({ report }: { report: EcosystemReport }) {
  const { leo, storage } = report;
  return (
    <StatCards
      columns={4}
      items={[
        {
          key: "leo-cost",
          label: "Расход Leo",
          value: usd(leo.costUsd),
          hint: leo.costRub === null ? "без курса" : compactMoney(leo.costRub),
          icon: Coins,
        },
        {
          key: "leo-requests",
          label: "Запросы Leo",
          value: integer(leo.requests),
          hint: `${integer(leo.failed)} ошибок · ${integer(leo.activeUsers)} пользователей`,
          icon: Boxes,
        },
        {
          key: "leo-tokens",
          label: "Токены Leo",
          value: tokens(leo.inputTokens + leo.outputTokens),
          hint: `вход ${tokens(leo.inputTokens)} · выход ${tokens(leo.outputTokens)}`,
          icon: FileText,
        },
        {
          key: "storage",
          label: "Хранилище",
          value: gib(storage.usedBytes),
          hint: `${integer(storage.files)} файлов · ${integer(storage.over90)} пользователей выше 90%`,
          icon: HardDrive,
        },
        {
          key: "storage-80",
          label: "Выше 80% лимита",
          value: integer(storage.over80),
          hint: `${gib(storage.limitBytes)} на пользователя`,
          icon: HardDrive,
        },
        {
          key: "storage-100",
          label: "Выше 100% лимита",
          value: integer(storage.over100),
          hint: `${integer(storage.over90)} выше 90%`,
          icon: HardDrive,
        },
      ]}
    />
  );
}
