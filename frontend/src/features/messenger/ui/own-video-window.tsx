import { OwnVideo } from "./call-media";
import { useDragPlace } from "./use-drag-place";

/**
 * Своя камера поверх звонка. Сначала стоит справа над кнопками, где не закрывает ни имя, ни ключ; дальше — там,
 * куда её перетащили. Размер повторяет форму кадра: широкая камера ноутбука не обрезается по бокам. Кнопки звонка
 * лежат выше окошка, поэтому закрыть их им нельзя.
 */
export function OwnVideoWindow() {
  const place = useDragPlace();
  return (
    <div className="pointer-events-none absolute inset-3 top-[calc(0.75rem+env(safe-area-inset-top))] bottom-[calc(0.75rem+env(safe-area-inset-bottom))] z-10">
      <button
        type="button"
        aria-label="Ваше видео: перетащите или двигайте стрелками"
        {...place}
        className="pointer-events-auto absolute right-0 bottom-40 cursor-grab touch-none select-none overflow-hidden rounded-2xl border border-white/20 bg-black shadow-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white active:cursor-grabbing lg:bottom-0"
      >
        <OwnVideo className="pointer-events-none block h-auto max-h-44 w-auto max-w-40 sm:max-h-60 sm:max-w-60" />
      </button>
    </div>
  );
}
