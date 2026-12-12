/** Как часто и как долго кабинет спрашивает о фоновом импорте прайса. */
export const POLL_INTERVAL_MS = 1500;
export const POLL_LIMIT_MS = 15 * 60_000;

// Причины, по которым импорт не состоялся, — словами магазина.
const REASONS: Record<string, string> = {
  store_import_empty_file: "Файл пустой.",
  store_import_image_file: "Это картинка: загрузите таблицу, PDF или документ с текстом.",
  store_import_no_text: "В файле нет текста — возможно, это скан. Загрузите таблицу или PDF с текстом.",
  store_import_unsupported_file: "Этот формат не поддерживается: загрузите Excel, CSV, PDF или документ.",
  store_import_unreadable_file: "Файл повреждён или защищён паролем.",
  store_import_empty_workbook: "В книге нет листов.",
  store_import_too_large: "Файл больше 20 МБ.",
  file_missing: "Файл не дошёл до хранилища, загрузите его ещё раз.",
  import_failed: "Импорт прервался, попробуйте ещё раз.",
};

/** Понятная причина неудачного импорта по её коду. */
export function importFailure(code: string | null | undefined): string {
  return (code && REASONS[code]) || "Не удалось прочитать файл.";
}
