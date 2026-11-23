/**
 * Срезы сервера, у которых ещё нет API. Список пуст после G9: каждый оставшийся экран читает свой API, а моки
 * удалённых срезов удалены. Механизм сохранён для будущих срезов: срез уходит из списка в том же изменении, что
 * приносит его API.
 */
const UNSERVED_SLICES: ReadonlySet<string> = new Set();

/** Работает ли кабинет на моках разработки (`npm run dev`): то же условие, что в main.tsx; в сборке — false. */
export const MOCK_API = import.meta.env.DEV && import.meta.env.MODE !== "api";

/** Отвечает ли сейчас кому-то API среза сервера `slice`: настоящий или моки разработки. */
export const isServed = (slice: string) => MOCK_API || !UNSERVED_SLICES.has(slice);
