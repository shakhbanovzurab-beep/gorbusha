/** Границы и шаг температуры модели Leo — те же, что проверяет сервер (0…2, сотые). */
export const TEMPERATURE_MIN = 0;
export const TEMPERATURE_MAX = 2;
export const TEMPERATURE_STEP = 0.05;

/** Что ввёл администратор: пусто — встроенная температура, число в границах или ошибка. */
export type TemperatureInput = { kind: "built-in" } | { kind: "value"; value: number } | { kind: "invalid" };

/** Разбор поля; запятая принимается как десятичный разделитель. */
export function parseTemperature(raw: string): TemperatureInput {
  const text = raw.trim().replace(",", ".");
  if (text === "") return { kind: "built-in" };
  const value = Number(text);
  if (!Number.isFinite(value) || value < TEMPERATURE_MIN || value > TEMPERATURE_MAX) return { kind: "invalid" };
  return { kind: "value", value };
}
