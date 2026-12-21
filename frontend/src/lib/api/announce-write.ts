/*
 * Сообщить ленте изменений данных о записи в API. Правила доменов и сама лента не нужны для первого показа
 * страницы, поэтому грузятся при первой успешной записи, а не в начальном бандле.
 */

const WRITE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

/** Успешная запись `method` по `pathname`: её домены уходят другим экранам и вкладкам. */
export function announceWrite(method: string, pathname: string): void {
  if (!WRITE_METHODS.has(method.toUpperCase())) return;
  void Promise.all([import("./changed-domains"), import("@/lib/data-changes")])
    .then(([{ changedDomains }, { announceChanges }]) => announceChanges(changedDomains(method, pathname)))
    .catch(() => {
      // Модуль не загрузился (связь пропала, вышла новая версия): теряется только скорость, экраны перечитают
      // данные при возвращении на вкладку и по своим таймерам.
    });
}
