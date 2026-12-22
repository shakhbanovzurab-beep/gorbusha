const FIRST_ATTEMPT_MS = 2_000;
const EVERY_MS = 5_000;
const GIVE_UP_MS = 30_000;

export interface RecoveryActions {
  /** Заново найти путь между браузерами; ждущая сторона здесь ничего не делает. */
  restart: () => void;
  giveUp: () => void;
}

/**
 * Восстановление связи посреди звонка. Короткий провал чаще проходит сам, поэтому первая попытка — через две
 * секунды, дальше каждые пять; через полминуты молчания звонок окончен.
 */
export class CallRecovery {
  private attempt: ReturnType<typeof setTimeout> | null = null;
  private deadline: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly actions: RecoveryActions) {}

  /** Связь пропала или ещё не установилась. */
  begin(firstAttemptIn = FIRST_ATTEMPT_MS): void {
    this.deadline ??= setTimeout(() => {
      this.stop();
      this.actions.giveUp();
    }, GIVE_UP_MS);
    this.attempt ??= setTimeout(() => this.tryNow(), firstAttemptIn);
  }

  /** Связь точно потеряна или сеть только что вернулась: ждать нечего. Вне провала ничего не делает. */
  tryNow(): void {
    if (this.deadline === null) return;
    if (this.attempt !== null) clearTimeout(this.attempt);
    this.attempt = setTimeout(() => this.tryNow(), EVERY_MS);
    this.actions.restart();
  }

  stop(): void {
    if (this.attempt !== null) clearTimeout(this.attempt);
    if (this.deadline !== null) clearTimeout(this.deadline);
    this.attempt = null;
    this.deadline = null;
  }
}
