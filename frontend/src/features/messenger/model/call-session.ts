import { fingerprintsOf, randomHex } from "./call-key";
import { KeyExchange } from "./call-key-exchange";
import { CallLink, type LinkMessage } from "./call-link";
import { upkeep } from "./call-quality";
import { CallRecovery } from "./call-recovery";
import { type CallState, useCallStore } from "./call-state";
import { type CallFrame, sendCallFrame } from "./call-transport";
import { iceServers } from "./ice-servers";
import { PeerCandidates } from "./peer-candidates";

// Соединение после ответа обычно встаёт за секунду; десять — повод искать другой путь.
const CONNECT_WITHIN_MS = 10_000;

export type SessionEnd = "lost" | "tampered" | "failed";

export interface CallIds {
  callId: string;
  conversationId: string;
}

const textOf = (value: unknown) => (typeof value === "string" && value !== "" ? value : null);

/** Один звонок от первого кадра до закрытия соединения; кто и чем его закончил, решает `call.ts`. */
export class CallSession {
  private link: CallLink | null = null;
  private readonly key = new KeyExchange();
  private readonly recovery = new CallRecovery({ restart: () => this.restart(), giveUp: () => this.ended("lost") });
  private readonly candidates = new PeerCandidates();
  private restartId = "";
  // Кадры применяются по одному: адреса не обгоняют описание, перезапуск — первый ответ.
  private work: Promise<void> = Promise.resolve();
  private stopUpkeep: (() => void) | null = null;
  private closed = false;

  constructor(
    private readonly ids: CallIds,
    private readonly caller: boolean,
    private readonly ended: (reason: SessionEnd) => void,
  ) {}

  /** Позвонить: приглашение уходит с обязательством, по которому собеседник проверит ключ. */
  async invite(stream: MediaStream, media: string): Promise<void> {
    const link = await this.connect();
    await link.offer(async (sdp) => {
      this.say("call.invite", { media, sdp, commit: await this.key.promise(sdp) });
    }, stream);
  }

  /** Принять: предложение разбирается, пока человек разрешает микрофон. */
  async accept(invite: CallFrame, devices: Promise<MediaStream>): Promise<void> {
    const offer = textOf(invite.sdp) ?? "";
    this.candidates.device = textOf(invite.device);
    if (!this.key.promised(offer, textOf(invite.commit))) this.show({ key: { state: "unknown" } });
    const considered = this.connect().then(async (link) => {
      await link.consider(offer);
      return link;
    });
    const [link, stream] = await Promise.all([considered, devices]);
    if (this.closed) return;
    this.recovery.begin(CONNECT_WITHIN_MS);
    await link.answer((sdp) => {
      this.key.calleeSdp = sdp;
      this.say("call.answer", { sdp, nonce: this.key.nonce });
    }, stream);
  }

  receive(frame: CallFrame): void {
    this.work = this.work.then(() => this.apply(frame)).catch(() => this.ended("failed"));
  }
  /** Сеть вернулась: если связь потеряна, новый путь ищется сразу. */
  readonly networkBack = () => this.recovery.tryNow();

  setCamera(track: MediaStreamTrack | null): Promise<void> {
    return this.link?.setCamera(track) ?? Promise.resolve();
  }

  tellState(): void {
    const { muted, cameraOn } = useCallStore.getState();
    this.link?.say({ type: "state", microphone: !muted, camera: cameraOn });
  }

  close(): void {
    this.closed = true;
    this.recovery.stop();
    this.stopUpkeep?.();
    this.link?.close();
  }

  private show(change: Partial<CallState>): void {
    if (!this.closed) useCallStore.setState(change);
  }

  private say(type: string, fields: Record<string, unknown> = {}): void {
    if (this.closed) return;
    sendCallFrame({ type, call_id: this.ids.callId, conversation_id: this.ids.conversationId, ...fields });
  }

  private async connect(): Promise<CallLink> {
    const servers = await iceServers();
    if (this.closed) throw new Error("звонок уже окончен");
    const link = new CallLink(servers, {
      candidate: (candidate) => this.say("call.ice", { candidate }),
      track: (track) => {
        const tracks = useCallStore.getState().remoteStream?.getTracks() ?? [];
        this.show({ remoteStream: new MediaStream([...tracks, track]) });
      },
      health: (health) => this.healthChanged(health),
      opened: () => void this.channelOpened(),
      message: (message) => void this.told(message),
    });
    this.link = link;
    this.candidates.connect(link);
    return link;
  }

  private async apply(frame: CallFrame): Promise<void> {
    if (this.closed) return;
    const sdp = textOf(frame.sdp);
    if (frame.type === "call.ice") this.candidates.take(frame);
    else if (sdp === null) return;
    else if (frame.type === "call.answer" && this.caller) await this.answered(frame, sdp);
    else if (frame.type === "call.restart" && !this.caller) await this.restarted(frame, sdp);
    else if (frame.type === "call.restarted" && frame.nonce === this.restartId) await this.rerouted(sdp);
  }

  private async answered(frame: CallFrame, sdp: string): Promise<void> {
    if (this.key.calleeSdp !== "") return;
    this.candidates.device = textOf(frame.device);
    const checkable = this.key.answered(sdp, textOf(frame.nonce));
    this.show({ status: "connecting", ...(checkable ? {} : { key: { state: "unknown" } }) });
    this.recovery.begin(CONNECT_WITHIN_MS);
    await this.link?.accept(sdp);
  }

  private async restarted(frame: CallFrame, sdp: string): Promise<void> {
    if (!this.link || !this.sameKey(sdp, this.key.callerSdp)) return;
    await this.link.consider(sdp);
    await this.link.answer((answer) => this.say("call.restarted", { sdp: answer, nonce: frame.nonce }));
  }

  private async rerouted(sdp: string): Promise<void> {
    this.restartId = "";
    if (this.sameKey(sdp, this.key.calleeSdp)) await this.link?.accept(sdp);
  }

  /** Перезапуск меняет адреса, но не ключ: другой отпечаток — уже не тот собеседник. */
  private sameKey(sdp: string, first: string): boolean {
    if (fingerprintsOf(sdp) === fingerprintsOf(first)) return true;
    this.ended("tampered");
    return false;
  }

  private restart(): void {
    if (!this.caller) return;
    this.work = this.work
      .then(async () => {
        if (this.closed) return;
        this.restartId = randomHex(16);
        await this.link?.restart((sdp) => this.say("call.restart", { sdp, nonce: this.restartId }));
      })
      // Не вышло сейчас — следующая попытка через пять секунд.
      .catch(() => undefined);
  }

  private healthChanged(health: "up" | "shaky" | "down"): void {
    if (health !== "up") {
      this.recovery.begin();
      if (health === "down") this.recovery.tryNow();
      this.show({ reconnecting: true });
      return;
    }
    this.recovery.stop();
    this.show({ status: "active", reconnecting: false, startedAt: useCallStore.getState().startedAt ?? Date.now() });
    if (this.stopUpkeep !== null || !this.link) return;
    const tell = { alive: () => this.say("call.alive"), weak: (weak: boolean) => this.show({ weak }) };
    this.stopUpkeep = upkeep(this.link.connection, tell);
    void this.link.limitVideo();
  }

  private async channelOpened(): Promise<void> {
    this.tellState();
    if (!this.caller || !this.key.checkable) return;
    this.link?.say({ type: "key", nonce: this.key.nonce });
    this.showKey(await this.key.emoji());
  }

  private async told(message: LinkMessage): Promise<void> {
    if (message.type === "state") {
      this.show({ peerMuted: !message.microphone, peerCameraOn: message.camera });
      return;
    }
    if (this.caller || !this.key.checkable) return;
    if (await this.key.revealed(message.nonce)) this.showKey(await this.key.emoji());
    else this.ended("tampered");
  }

  private showKey(emoji: string[] | null): void {
    this.show({ key: emoji ? { state: "ready", emoji } : { state: "unknown" } });
  }
}
