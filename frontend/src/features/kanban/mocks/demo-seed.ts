import type { BoardSummary } from "../domain/boards-contract";
import type { Card } from "../domain/tasks-contract";
import { at, blankCard, column, day, subtask } from "./demo-builders";
import { shopSeed } from "./demo-shop-seed";
import type { DemoKanban } from "./demo-types";

export function seedKanban(): DemoKanban {
  const summary: BoardSummary = {
    id: "board-demo",
    name: "Разработка",
    icon: "rocket",
    jira: null,
    incoming: false,
    task_count: 10,
    created_at: at(-24 * 20),
  };

  const cards: Card[] = [
    blankCard("task-1", "Собрать прайсы поставщиков", "todo", {
      priority: "high",
      assignee: { user_id: null, name: "Анна" },
      due_on: day(2),
      subtasks_done: 2,
      subtasks_total: 5,
    }),
    blankCard("task-2", "Разобрать три формата Excel", "todo", {
      priority: "medium",
      assignee: { user_id: null, name: "Тимур" },
      due_on: day(5),
    }),
    blankCard("task-3", "Сверстать дашборд", "in_progress", {
      priority: "high",
      assignee: { user_id: null, name: "Анна" },
      comment_count: 2,
      attachment_count: 1,
    }),
    blankCard("task-4", "Сравнение цен по странам", "in_progress", { priority: "medium", due_on: day(4) }),
    blankCard("task-5", "Категории товаров", "in_progress", { due_on: day(1) }),
    blankCard("task-6", "Проверить парсер на файлах", "in_progress", {
      priority: "high",
      assignee: { user_id: null, name: "Тимур" },
    }),
    blankCard("task-7", "Обновить пустые состояния", "done"),
    blankCard("task-8", "Экспорт прайса в CSV", "done"),
    blankCard("task-9", "Уведомления о заказах", "todo", { priority: "low", due_on: day(10) }),
    blankCard("task-10", "Редизайн карточки товара", "done"),
  ];

  const cardIds: Record<string, string[]> = {
    "col-backlog": ["task-1", "task-2", "task-9"],
    "col-progress": ["task-3", "task-4"],
    "col-review": ["task-5", "task-6"],
    "col-done": ["task-7", "task-8", "task-10"],
  };

  const shop = shopSeed();

  return {
    boards: [
      {
        summary,
        columns: [
          { head: column("col-backlog", "Бэклог", "todo", "gray"), cardIds: cardIds["col-backlog"] },
          { head: column("col-progress", "В работе", "in_progress", "blue"), cardIds: cardIds["col-progress"] },
          { head: column("col-review", "На проверке", "in_progress", "amber"), cardIds: cardIds["col-review"] },
          { head: column("col-done", "Готово", "done", "green"), cardIds: cardIds["col-done"] },
        ],
        cards: Object.fromEntries(cards.map((item) => [item.id, item])),
        revision: 1,
      },
      shop.board,
    ],
    incoming: { board_id: null, open: 0 },
    descriptions: {
      "task-1": "Нужны актуальные прайсы от трёх поставщиков: наличие, предзаказ и основной прайс.",
      "task-3": "Сводка по товарам, партиям и деньгам. Все числа считаются из загруженных прайсов.",
      ...shop.descriptions,
    },
    subtasks: {
      "task-1": [
        subtask("sub-1", "Собрать файлы", true),
        subtask("sub-2", "Прислать поставщикам", true),
        subtask("sub-3", "Проверить структуру", false),
        subtask("sub-4", "Загрузить в кабинет", false),
        subtask("sub-5", "Сверить цены", false),
      ],
      ...shop.subtasks,
    },
    comments: {
      "task-3": [
        {
          id: "comment-1",
          author: { user_id: "user-2", name: "Тимур", is_you: false },
          body: "Макет готов, посмотрите раскладку карточек.",
          created_at: at(-26),
          edited_at: null,
        },
        {
          id: "comment-2",
          author: { user_id: "user-1", name: "Анна", is_you: true },
          body: "Забираю в работу, сегодня покажу первый вариант.",
          created_at: at(-20),
          edited_at: null,
        },
      ],
      ...shop.comments,
    },
  };
}
