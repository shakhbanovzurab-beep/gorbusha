/** Второе нажатие позже этого — уже новое нажатие, а не двойное. */
export const DOUBLE_PRESS_MS = 300;

/** Отличает одно нажатие от двойного: одиночное срабатывает, когда второго точно не будет. */
export class DoublePress {
  private waiting: ReturnType<typeof setTimeout> | null = null;

  press(once: () => void, twice: () => void): void {
    if (this.waiting !== null) {
      this.forget();
      twice();
      return;
    }
    this.waiting = setTimeout(() => {
      this.waiting = null;
      once();
    }, DOUBLE_PRESS_MS);
  }

  forget(): void {
    if (this.waiting !== null) clearTimeout(this.waiting);
    this.waiting = null;
  }
}
