import type { BoardSummary } from "../domain/boards-contract";
import type { Card, Comment, Subtask } from "../domain/tasks-contract";
import { at, blankCard, column, day, subtask } from "./demo-builders";
import type { DemoBoard } from "./demo-types";

/** The shop's own board: procurement, payments and receiving, apart from the supplier's product board. */
export function shopSeed(): {
  board: DemoBoard;
  descriptions: Record<string, string>;
  subtasks: Record<string, Subtask[]>;
  comments: Record<string, Comment[]>;
} {
  const summary: BoardSummary = {
    id: "board-store",
    name: "Закупки магазина",
    icon: "shopping-cart",
    jira: null,
    incoming: false,
    task_count: 9,
    created_at: at(-24 * 14),
  };

  const cards: Card[] = [
    blankCard("store-1", "Собрать заказ на iPhone 15 Pro", "todo", {
      priority: "high",
      assignee: { user_id: null, name: "Игорь" },
      due_on: day(1),
      subtasks_done: 1,
      subtasks_total: 3,
    }),
    blankCard("store-2", "Сверить остатки у Смирнова", "todo", {
      priority: "medium",
      assignee: { user_id: null, name: "Ольга" },
      due_on: day(3),
    }),
    blankCard("store-3", "Заказать чехлы MagSafe", "todo", { priority: "low", due_on: day(4) }),
    blankCard("store-4", "Отправить заказ ЗК-2048", "in_progress", {
      priority: "high",
      assignee: { user_id: null, name: "Игорь" },
      comment_count: 1,
    }),
    blankCard("store-5", "Оплатить счёт Global Devices", "in_progress", {
      priority: "high",
      due_on: day(0),
    }),
    blankCard("store-6", "Принять партию из ЗК-2046", "in_progress", {
      priority: "medium",
      assignee: { user_id: null, name: "Игорь" },
      due_on: day(2),
    }),
    blankCard("store-7", "Согласовать цены с ТехноЛайн", "done"),
    blankCard("store-8", "Проверить накладную ЗК-2047", "done"),
    blankCard("store-9", "Обновить витрину Samsung", "done"),
  ];

  return {
    board: {
      summary,
      columns: [
        {
          head: column("shop-todo", "Нужно заказать", "todo", "gray"),
          cardIds: ["store-1", "store-2", "store-3"],
        },
        {
          head: column("shop-ordered", "Заказано", "in_progress", "blue"),
          cardIds: ["store-4", "store-5"],
        },
        {
          head: column("shop-transit", "В пути", "in_progress", "amber"),
          cardIds: ["store-6"],
        },
        {
          head: column("shop-done", "Принято", "done", "green"),
          cardIds: ["store-7", "store-8", "store-9"],
        },
      ],
      cards: Object.fromEntries(cards.map((item) => [item.id, item])),
      revision: 1,
    },
    descriptions: {
      "store-1": "Четыре iPhone 15 Pro 256 ГБ и три AirPods Pro 2. Проверить наличие чехлов MagSafe.",
      "store-6": "Сверить комплектацию LG OLED55 C4 и Dyson V15 при приёмке, подписать документы.",
    },
    subtasks: {
      "store-1": [
        subtask("store-sub-1", "Сверить остатки", true),
        subtask("store-sub-2", "Добавить в заказ", false),
        subtask("store-sub-3", "Отправить поставщику", false),
      ],
    },
    comments: {
      "store-4": [
        {
          id: "store-comment-1",
          author: { user_id: "user-1", name: "Игорь", is_you: true },
          body: "Отправил поставщику, ждём подтверждение до конца дня.",
          created_at: at(-3),
          edited_at: null,
        },
      ],
    },
  };
}
