// Примерный ответ по схеме OpenAPI: каждый экран получает заполненные данные с длинными названиями и крупными суммами,
// на которых вёрстка и ломается. Значение выбирается по имени поля, иначе по типу; одинаковый запрос даёт одно и то же.
import { readFileSync } from "node:fs";

const CONTRACT = JSON.parse(readFileSync(new URL("../../../../backend/openapi.json", import.meta.url), "utf8"));
const NOW = Date.now();
const HOUR = 3_600_000;
const MAX_DEPTH = 9;
const ITEMS = 6;

const PRODUCTS = [
  "Смартфон Apple iPhone 17 Pro Max 1 ТБ «Космический оранжевый» eSIM + nano-SIM",
  "Пылесос Dyson V15 Detect Absolute",
  "Ноутбук ASUS ROG Zephyrus G16 GU605CX-QR083W (Core Ultra 9, 64 ГБ, RTX 5090)",
  "Наушники Sony WH-1000XM6",
  "Телевизор Samsung QE85QN990F Neo QLED 8K 85″",
  "Робот-пылесос Xiaomi X20 Max",
];
const PEOPLE = ["Константин Александров-Вознесенский", "Анна Ли", "Мария Петрова", "Ян Цой", "Ольга Ким", "Иван Орлов"];
const COMPANIES = [
  "ООО «Торговый дом Электроника-Северо-Запад»",
  "ТехноКит",
  "ООО «Гаджет Плюс»",
  "МобилСити",
  "Дельта",
  "iPoint",
];
const TEXT =
  "Добрый день! Подтвердите, пожалуйста, наличие и цену на всю партию: https://gorbusha.tech/app/products?query=iphone-17-pro-max-1tb-esim";
const pick = (list, index) => list[index % list.length];

/** Строки по имени поля; первое совпадение выигрывает. */
const STRINGS = [
  [/currency/, () => "RUB"],
  [/(^|_)(language|locale)$/, () => "ru"],
  [/time_?zone/, () => "Europe/Moscow"],
  [/country/, () => "RU"],
  [/(^|_)color$/, (i) => pick(["#2563eb", "#16a34a", "#ea580c", "#9333ea"], i)],
  [/phone/, () => "+79161234567"],
  [/telegram/, () => "@electronika_opt"],
  [/email|address$/, (i) => `purchasing.department.${i}@elektronika-severo-zapad.example`],
  [/city/, (i) => pick(["Санкт-Петербург", "Москва", "Ростов-на-Дону"], i)],
  [/(url|link|href)$/, () => "https://gorbusha.tech/app/dashboard"],
  [/mime|content_type|media_type/, () => "application/pdf"],
  [/file_?name|filename/, () => "Прайс-лист_поставщика_на_декабрь_2026_итоговая_версия.xlsx"],
  [/(store|supplier|company|vendor|legal|organization|account|counterpart)(_name)?$/, (i) => pick(COMPANIES, i)],
  [
    /(author|contact|owner|sender|from|assignee|user|full|display|customer|created_by)(_name)?$/,
    (i) => pick(PEOPLE, i),
  ],
  [/number|sku|article|barcode/, (i) => `G-2026-00${1840 + i}`],
  [/(^|_)(name|title|subject|product|label|topic)$/, (i) => pick(PRODUCTS, i)],
  [/(text|body|description|snippet|comment|message|note|content|preview|summary|reason)/, () => TEXT],
];

function text(key, schema, index) {
  if (schema.format === "date-time") return new Date(NOW - index * 7 * HOUR).toISOString();
  if (schema.format === "date") return new Date(NOW - index * 24 * HOUR).toISOString().slice(0, 10);
  if (schema.format === "uuid") return `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`;
  if (schema.pattern?.includes("\\d")) return `${(index + 1) * 1_249_990}.00`;
  const rule = STRINGS.find(([name]) => name.test(key));
  return rule ? rule[1](index) : `${key}-${index + 1}`;
}

const flag = (key) =>
  /enabled|allowed|active|available|can_|read|seen|delivered|configured|connected|in_stock/.test(key);

function number(key, schema, index) {
  if (/percent|share|ratio|progress|delta/.test(key)) return 12.5;
  const value = /seq|revision|position|version/.test(key) ? index + 1 : 1284 + index * 37;
  return Math.max(schema.minimum ?? value, Math.min(schema.maximum ?? value, value));
}

const resolve = (schema) =>
  schema.$ref ? resolve(CONTRACT.components.schemas[schema.$ref.split("/").at(-1)]) : schema;

/** Значение по схеме. `overrides` — готовые значения по имени схемы: `(index) => значение`. */
export function sample(raw, overrides = {}, key = "", index = 0, depth = 0) {
  const name = raw.$ref?.split("/").at(-1);
  if (name && overrides[name]) {
    return { ...sample(CONTRACT.components.schemas[name], overrides, key, index, depth), ...overrides[name](index) };
  }
  const schema = resolve(raw);
  const next = (child, childKey, childIndex) => sample(child, overrides, childKey, childIndex, depth + 1);
  if ("const" in schema) return schema.const;
  if (schema.enum) return pick(schema.enum, index);
  const variants = schema.anyOf ?? schema.oneOf;
  if (variants) {
    const nullable = variants.some((variant) => variant.type === "null");
    const empty = depth > MAX_DEPTH || /cursor|deleted|archived|blocked|expires|error|avatar|image|cancel/.test(key);
    if (nullable && empty) return null;
    const values = variants.filter((variant) => variant.type !== "null");
    return next(pick(values, nullable ? 0 : index), key, index);
  }
  if (schema.allOf) return next(schema.allOf[0], key, index);
  if (schema.type === "array") {
    const count = depth > MAX_DEPTH ? 0 : Math.min(schema.maxItems ?? ITEMS, Math.max(schema.minItems ?? 0, ITEMS));
    return Array.from({ length: count }, (_, item) => next(schema.items ?? {}, key.replace(/s$/, ""), item));
  }
  if (schema.properties) {
    return Object.fromEntries(
      Object.entries(schema.properties).map(([field, child]) => [field, next(child, field, index)]),
    );
  }
  if (schema.type === "string") return text(key, schema, index);
  if (schema.type === "integer" || schema.type === "number") return number(key, schema, index);
  if (schema.type === "boolean") return flag(key);
  return schema.type === "object" ? {} : null;
}

const ROUTES = Object.entries(CONTRACT.paths).map(([path, operations]) => ({
  path,
  operations,
  // Точный путь важнее пути с параметром: /tasks/today раньше /tasks/{task_id}.
  params: path.split("{").length,
  pattern: new RegExp(`^${path.replaceAll(/\{[^}]+\}/g, "[^/]+")}$`),
}));

/** Схема успешного JSON-ответа на запрос; undefined — такого пути в контракте нет. */
export function responseSchema(method, pathname) {
  const route = ROUTES.filter((item) => item.pattern.test(pathname) && item.operations[method]).sort(
    (a, b) => a.params - b.params,
  )[0];
  if (!route) return undefined;
  const [status, response] = Object.entries(route.operations[method].responses).find(([code]) => code < "300") ?? [];
  return status && { status: Number(status), schema: response.content?.["application/json"]?.schema };
}
