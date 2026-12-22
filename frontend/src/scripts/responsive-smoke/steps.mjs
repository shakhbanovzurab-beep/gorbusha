// Состояния, которые открывает палец: меню, диалоги, шторки, списки выбора, переписка. [роль, имя, адрес, действие].
const button =
  (name, options = {}) =>
  (page) =>
    page
      .getByRole("button", { name, ...options })
      .filter({ visible: true })
      .first()
      .tap();

const text =
  (value, index = 0) =>
  (page) =>
    page.getByText(value).filter({ visible: true }).nth(index).tap();

const menu = button("Меню", { exact: true });

/** Действия по очереди: следующее ждёт, пока доиграет анимация предыдущего. */
const chain =
  (...steps) =>
  async (page) => {
    for (const [index, step] of steps.entries()) {
      if (index > 0) await page.waitForTimeout(400);
      await step(page);
    }
  };

const settings = chain(
  menu,
  (page) => page.locator("[data-slot=sidebar-footer] button").last().tap(),
  (page) => page.getByRole("menuitem", { name: "Настройки" }).tap(),
);

export const STEPS = [
  ["supplier", "menu", "/app/dashboard", menu],
  [
    "supplier",
    "leo",
    "/app/orders",
    async (page) => {
      await page.locator("[data-slot=leo-launcher] button").tap();
      await page.locator("#leo-panel").waitFor({ timeout: 15_000 });
    },
  ],
  ["supplier", "layout", "/app/dashboard", (page) => page.locator("[data-slot=panel-header] button").last().tap()],
  ["supplier", "widgets", "/app/dashboard", button("Виджеты")],
  ["supplier", "settings", "/app/dashboard", settings],
  [
    "supplier",
    "settings-phone-bar",
    "/app/dashboard",
    chain(settings, button("Внешний вид"), (page) =>
      page.locator("[data-slot=phone-bar-settings] button").nth(2).tap(),
    ),
  ],
  ["supplier", "palette", "/app/dashboard", chain(menu, text("Что ищете?"))],
  ["supplier", "product-filters", "/app/products", button(/^Фильтры/)],
  ["supplier", "product-sort", "/app/products", (page) => page.getByRole("combobox").first().tap()],
  ["supplier", "product", "/app/products", text("Наушники Sony")],
  ["supplier", "order", "/app/orders", text("G-2026-001840")],
  ["supplier", "store-card", "/app/stores", text("Смартфон Apple")],
  ["supplier", "event", "/app/calendar", button("Добавить событие")],
  ["supplier", "task-new", "/app/kanban", button("Добавить задачу")],
  ["supplier", "task", "/app/kanban", (page) => page.locator("[data-card-open]").nth(1).tap({ force: true })],
  ["supplier", "board-fields", "/app/kanban", button("Поля")],
  ["supplier", "whiteboard-new", "/app/whiteboards", button("Новая доска")],
  ["supplier", "meeting-new", "/app/meetings", button("Новая встреча")],
  ["supplier", "chat", "/app/messages", text("Пылесос Dyson")],
  ["supplier", "letter", "/app/inbox", text("Анна Ли")],
  ["supplier", "mail-folders", "/app/inbox", (page) => page.locator("button").filter({ visible: true }).first().tap()],
  ["supplier", "ticket-new", "/app/support", button("Новое обращение")],
  [
    "supplier",
    "file-menu",
    "/app/file-manager",
    (page) => page.locator("[data-slot=card-action] button").first().tap(),
  ],
  ["store", "catalogue-filters", "/store/products", button(/^Фильтры/)],
  ["store", "catalogue-product", "/store/products", text("Наушники Sony WH")],
  ["store", "catalogue-markup", "/store/products", button(/^Наценка/)],
  ["store", "catalogue-export", "/store/products", button("Экспорт")],
  ["store", "draft", "/store/orders", text("Черновик", 1)],
  ["store", "purchase", "/store/orders", text("G-2026-001841")],
  ["store", "stock-add", "/store/my-products", button(/^Добавить/)],
  ["store", "categories", "/store/my-products", button("Категории", { exact: true })],
  ["store", "sale-add", "/store/sales", button(/^Добавить/)],
  ["store", "sale", "/store/sales", text("G-2026-001840")],
  ["store", "supplier-card", "/store/suppliers", button("Подробнее")],
  ["admin", "account-add", "/admin/users", button("Добавить аккаунт")],
  ["admin", "plan-add", "/admin/plans", button("Новый тариф")],
  ["admin", "complaint", "/admin/complaints", text("reference-1")],
  ["admin", "conversation", "/admin/support", text("Пылесос Dyson")],
];
