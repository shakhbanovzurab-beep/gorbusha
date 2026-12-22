import { callKeyEmoji, commitmentTo, keepsPromise, randomHex } from "./call-key";

/** Обмен числами одного звонка: обещание звонящего, число ответившего, раскрытие обещанного. */
export class KeyExchange {
  readonly nonce = randomHex(32);
  callerSdp = "";
  calleeSdp = "";
  private theirNonce: string | null = null;
  private commit: string | null = null;

  /** Собеседник умеет сверять ключ; у прежней версии кабинета нет ни обещания, ни числа. */
  get checkable(): boolean {
    return this.commit !== null || this.theirNonce !== null;
  }

  /** Звонящий: обещание своего числа для приглашения. */
  promise(callerSdp: string): Promise<string> {
    this.callerSdp = callerSdp;
    return commitmentTo(callerSdp, this.nonce);
  }

  /** Ответивший: запомнить обещание звонящего. */
  promised(callerSdp: string, commit: string | null): boolean {
    this.callerSdp = callerSdp;
    this.commit = commit;
    return commit !== null;
  }

  /** Звонящий: число ответившего пришло, теперь своё можно раскрыть. */
  answered(calleeSdp: string, nonce: string | null): boolean {
    this.calleeSdp = calleeSdp;
    this.theirNonce = nonce;
    return nonce !== null;
  }

  /** Ответивший: раскрытое число должно быть тем самым, что обещано до ответа. */
  async revealed(nonce: string): Promise<boolean> {
    if (this.commit === null || !(await keepsPromise(this.commit, this.callerSdp, nonce))) return false;
    this.theirNonce = nonce;
    return true;
  }

  emoji(): Promise<string[] | null> {
    const caller = this.commit === null;
    return callKeyEmoji({
      callerSdp: this.callerSdp,
      calleeSdp: this.calleeSdp,
      callerNonce: caller ? this.nonce : (this.theirNonce ?? ""),
      calleeNonce: caller ? (this.theirNonce ?? "") : this.nonce,
    });
  }
}
