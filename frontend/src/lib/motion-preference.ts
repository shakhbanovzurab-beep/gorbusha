/**
 * Сколько движения хочет человек: «system» — как попросила система (`prefers-reduced-motion`), «on» — меньше
 * движения всегда, «off» — обычные анимации. Значение задаёт слайс настроек; общий код и анимации на JS
 * (Web Animations, canvas) читают его здесь, не зная, откуда оно пришло. CSS читает атрибут на <html>.
 */
export type MotionPreference = "system" | "on" | "off";

const QUERY = "(prefers-reduced-motion: reduce)";
let preference: MotionPreference = "system";
const listeners = new Set<() => void>();

function systemReduces(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.(QUERY).matches === true;
}

/** Уменьшать ли движение сейчас. */
export function prefersReducedMotion(): boolean {
  if (preference === "on") return true;
  if (preference === "off") return false;
  return systemReduces();
}

/** Задаёт выбор человека; подписчики узнают о смене. */
export function setMotionPreference(next: MotionPreference): void {
  if (next === preference) return;
  preference = next;
  for (const listener of listeners) listener();
}

/** Подписка на смену выбора и системной настройки; возвращает отписку. */
export function subscribeMotionPreference(listener: () => void): () => void {
  listeners.add(listener);
  const media = typeof window !== "undefined" ? window.matchMedia?.(QUERY) : undefined;
  media?.addEventListener("change", listener);
  return () => {
    listeners.delete(listener);
    media?.removeEventListener("change", listener);
  };
}
