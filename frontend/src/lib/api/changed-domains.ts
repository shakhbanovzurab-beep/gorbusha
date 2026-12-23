/*
 * Какие домены данных изменила успешная запись в API. Имена доменов — те же, что сервер называет в `invalidates`
 * действий Leo (`orders`, `catalog`, `inventory`…), и те, к которым экраны относят свои данные. Запросы, которые
 * ничего не меняют для других экранов (поиск через POST, выгрузки, ссылки на документы), и частые служебные записи
 * (автосохранение черновика, части загрузки, сцена доски, живая встреча) домены не меняют: иначе экраны перечитывали
 * бы данные на каждое нажатие клавиши.
 */

const WRITE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

const QUIET_WRITES: readonly RegExp[] = [
  /^\/v1\/(auth|ws|sessions|livekit|telegram|unsubscribe|shared|ai|open|billing|connectors)(\/|$)/,
  /^\/v1\/admin\/(session|agent)(\/|$)/,
  /^\/v1\/agent\/(?!memory(\/|$))/,
  /\/(query|export|exports|pdf|check|playground|test|rewrite|analysis|reading|download)$/,
  /\/exports\//,
  /\/invoice\/link$/,
  /\/(audio|part)\//,
  /\/note\/draft$/,
  /\/scene$/,
  /\/stopwatch\//,
  /\/timer(\/|$)/,
  /^\/v1\/mail\/drafts(\/|$)/,
  /^\/v1\/meetings\/(live|join|passes)\//,
  /^\/v1\/meetings\/.*\/(chat|hand|board|picture)$/,
  /\/messages\/[^/]+\/transcript$/,
];

const RULES: readonly (readonly [RegExp, readonly string[]])[] = [
  [/^\/v1\/(orders|drafts)(\/|$)/, ["orders", "analytics"]],
  [/^\/v1\/sales(\/|$)/, ["sales", "inventory", "analytics"]],
  [/^\/v1\/store\/markup$/, ["catalog", "inventory", "sales", "analytics"]],
  [/^\/v1\/store\/(products|product-categories|supply)(\/|$)/, ["inventory", "sales", "analytics"]],
  [/^\/v1\/catalog(\/|$)/, ["catalog", "analytics"]],
  [/^\/v1\/conversations(\/|$)/, ["messages"]],
  [/^\/v1\/mail(\/|$)/, ["mail"]],
  [/^\/v1\/(tasks|boards|stickers)(\/|$)/, ["tasks"]],
  [/^\/v1\/calendar(\/|$)/, ["calendar"]],
  [/^\/v1\/(files|me\/uploads)(\/|$)/, ["files"]],
  [/^\/v1\/(notes|me\/sessions)(\/|$)/, ["notes", "meetings"]],
  [/^\/v1\/meetings(\/|$)/, ["meetings"]],
  [/^\/v1\/whiteboards(\/|$)/, ["whiteboards"]],
  [/^\/v1\/agent\/memory(\/|$)/, ["memory"]],
  [/^\/v1\/studio(\/|$)/, ["studio"]],
  [/^\/v1\/support(\/|$)/, ["support"]],
  [/^\/v1\/complaints(\/|$)/, ["complaints"]],
  [/^\/v1\/notifications(\/|$)/, ["notifications"]],
  [/^\/v1\/(api-access|shop-bot)(\/|$)/, ["api-access"]],
  // Переключатель трансляции меняет состав «Моих товаров».
  [/^\/v1\/account\/tools$/, ["account", "inventory"]],
  [/^\/v1\/(account|me|settings)(\/|$)/, ["account"]],
  [/^\/v1\/admin\/(users|accounts)(\/|$)/, ["admin-users", "analytics"]],
  [/^\/v1\/admin\/support(\/|$)/, ["admin-support", "support"]],
  [/^\/v1\/admin\/complaints(\/|$)/, ["admin-complaints", "complaints"]],
  [/^\/v1\/admin\/(plans|promo-codes)(\/|$)/, ["admin-plans"]],
];

/** Домены, которые изменила успешная запись `method` по пути `pathname`; чтение и тихие записи — пустой список. */
export function changedDomains(method: string, pathname: string): readonly string[] {
  if (!WRITE_METHODS.has(method.toUpperCase())) return [];
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (QUIET_WRITES.some((pattern) => pattern.test(path))) return [];
  for (const [pattern, domains] of RULES) if (pattern.test(path)) return domains;
  const admin = /^\/v1\/admin\/([a-z-]+)/.exec(path);
  return admin ? [`admin-${admin[1]}`] : [];
}
