import { createStreamerGuards } from "./streamer-guards";
import { createStreamerMask } from "./streamer-mask";

/** Размытие чисел и защита подсказок и копирования — одним модулем, который грузится, только когда нужен. */
export function createStreamerProtection() {
  const mask = createStreamerMask();
  const guards = createStreamerGuards();
  return {
    start() {
      mask.start();
      guards.start();
    },
    stop() {
      mask.stop();
      guards.stop();
    },
  };
}
