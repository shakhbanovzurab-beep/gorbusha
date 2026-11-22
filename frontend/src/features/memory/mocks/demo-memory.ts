import type { FactsPage, MemoryCounts, MemoryFact } from "../domain/contract";
import type { MemoryMessageReply, MemorySummary } from "../domain/summary-contract";

const at = (daysAgo: number) => new Date(Date.now() - daysAgo * 86_400_000).toISOString();

const fact = (
  id: string,
  kind: MemoryFact["kind"],
  statement: string,
  status: MemoryFact["status"],
  source: MemoryFact["source"]["kind"],
  daysAgo: number,
  pinned = false,
): MemoryFact => ({
  id,
  kind,
  statement,
  status,
  pinned,
  source: {
    kind: source,
    title: source === "meeting" ? "Планёрка по закупкам" : null,
    thread_id: null,
    message_id: null,
  },
  created_at: at(daysAgo),
});

let enabled = true;
let facts: MemoryFact[] = [
  fact("mem-1", "preference", "Отвечать кратко и сначала называть главное.", "active", "user_statement", 3, true),
  fact("mem-2", "fact", "Магазин работает в Москве, закупки ведёт Игорь Лебедев.", "active", "settings", 9),
  fact(
    "mem-3",
    "procedure",
    "Перед оплатой счёта поставщика сверять состав заказа с накладной.",
    "active",
    "user_statement",
    14,
  ),
  fact("mem-4", "goal", "Сократить долю товаров без остатка до 10% к концу квартала.", "candidate", "meeting", 1),
  fact("mem-5", "relationship", "Азамат из ТехноЛайн отвечает за отгрузки Apple.", "candidate", "meeting", 2),
  fact(
    "mem-6",
    "preference",
    "Сравнивать предложения поставщиков по цене и сроку доставки.",
    "candidate",
    "imported",
    40,
  ),
];

let summary: MemorySummary = {
  sections: [
    {
      title: "Работа", // i18n-ignore: демонстрационные данные памяти, не текст интерфейса
      body: "Магазин в Москве, закупки ведёт Игорь. Основные поставщики — ТехноЛайн, Смирнов и Global Devices.",
    },
    {
      title: "Как помогает Leo", // i18n-ignore: демонстрационные данные памяти, не текст интерфейса
      body: "Перед оплатой сверяет состав заказа с накладной и сравнивает предложения по цене и сроку.",
    },
  ],
  suggestions: ["Что я заказывал у ТехноЛайн?", "Какие поставщики работают быстрее всех?"],
  updated_at: at(1),
  stale: false,
};

const counts = (): MemoryCounts => ({
  active: facts.filter((item) => item.status === "active").length,
  candidates: facts.filter((item) => item.status === "candidate").length,
  imported: facts.filter((item) => item.source.kind === "imported").length,
});

const page = (items: MemoryFact[]): FactsPage => ({
  items,
  next_cursor: null,
  counts: counts(),
});

export const memoryDemo = {
  enabled: () => ({ enabled }),
  setEnabled: (next: boolean) => {
    enabled = next;
    return { enabled };
  },
  list: (query: URLSearchParams): FactsPage => {
    const kind = query.get("kind");
    const words = (query.get("q") ?? "").toLocaleLowerCase();
    const status = query.get("status");
    const source = query.get("source");
    const items = facts
      .filter((item) => (kind ? item.kind === kind : true))
      .filter((item) => (status ? item.status === status : item.status !== "forgotten"))
      .filter((item) => (source ? item.source.kind === source : true))
      .filter((item) => (words ? item.statement.toLocaleLowerCase().includes(words) : true))
      .toSorted((left, right) => {
        if (left.status !== right.status) return left.status === "candidate" ? -1 : 1;
        return right.created_at.localeCompare(left.created_at);
      });
    return page(items);
  },
  update: (id: string, patch: { statement?: string | null; pinned?: boolean | null }) => {
    const found = facts.find((item) => item.id === id);
    if (!found) return null;
    const next = {
      ...found,
      statement: patch.statement ?? found.statement,
      pinned: patch.pinned ?? found.pinned,
    };
    facts = facts.map((item) => (item.id === id ? next : item));
    summary = { ...summary, stale: true };
    return next;
  },
  accept: (id: string) => {
    const found = facts.find((item) => item.id === id);
    if (!found) return null;
    const next = { ...found, status: "active" as const };
    facts = facts.map((item) => (item.id === id ? next : item));
    summary = { ...summary, stale: true };
    return next;
  },
  forget: (id: string) => {
    facts = facts.map((item) => (item.id === id ? { ...item, status: "forgotten" as const } : item));
    summary = { ...summary, stale: true };
  },
  restore: (id: string) => {
    const found = facts.find((item) => item.id === id);
    if (!found) return null;
    const next = { ...found, status: "active" as const };
    facts = facts.map((item) => (item.id === id ? next : item));
    return next;
  },
  forgetAll: () => {
    facts = [];
    summary = { sections: [], suggestions: [], updated_at: null, stale: false };
  },
  turnDownImported: () => {
    facts = facts.filter((item) => item.source.kind !== "imported");
  },
  summary: () => summary,
  refreshSummary: () => {
    summary = { ...summary, updated_at: new Date().toISOString(), stale: false };
    return summary;
  },
  sendMessage: (message: string): MemoryMessageReply => ({
    answer: message.trim() ? "Понял. Я учту это в следующих ответах." : null,
    changes: [],
    summary: { ...summary, updated_at: new Date().toISOString(), stale: false },
  }),
};
