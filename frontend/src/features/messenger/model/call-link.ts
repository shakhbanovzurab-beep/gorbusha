/** Что собеседник говорит о себе по зашифрованному каналу звонка: сервер этого не видит. */
export type LinkMessage = { type: "key"; nonce: string } | { type: "state"; microphone: boolean; camera: boolean };

export interface LinkEvents {
  candidate: (candidate: RTCIceCandidateInit) => void;
  track: (track: MediaStreamTrack) => void;
  health: (health: "up" | "shaky" | "down") => void;
  opened: () => void;
  message: (message: LinkMessage) => void;
}

type Announce = (sdp: string) => void | Promise<void>;

const VIDEO_BITRATE = 1_800_000;
const HEALTH: Partial<Record<RTCPeerConnectionState, "up" | "shaky" | "down">> = {
  connected: "up",
  disconnected: "shaky",
  failed: "down",
};

/**
 * Соединение двух браузеров. Аудио и видео согласованы с самого начала, даже в голосовом звонке: камера, микрофон
 * и их замена не требуют новых переговоров, а значит и задержки.
 */
export class CallLink {
  readonly connection: RTCPeerConnection;
  private channel: RTCDataChannel | null = null;
  private audio: RTCRtpTransceiver | null = null;
  private video: RTCRtpTransceiver | null = null;
  private early: RTCIceCandidateInit[] = [];

  constructor(
    servers: RTCIceServer[],
    private readonly events: LinkEvents,
  ) {
    const connection = new RTCPeerConnection({ iceServers: servers, bundlePolicy: "max-bundle" });
    connection.onicecandidate = ({ candidate }) => {
      if (candidate) events.candidate(candidate.toJSON());
    };
    connection.ontrack = ({ track }) => events.track(track);
    connection.onconnectionstatechange = () => {
      const health = HEALTH[connection.connectionState];
      if (health) events.health(health);
    };
    this.connection = connection;
  }

  /** Предложение звонящего уходит раньше, чем начнётся сбор адресов: ни один не обгонит приглашение. */
  async offer(announce: Announce, stream: MediaStream): Promise<void> {
    this.audio = this.connection.addTransceiver("audio", { direction: "sendrecv" });
    this.video = this.connection.addTransceiver("video", { direction: "sendrecv" });
    this.openChannel();
    await this.attach(stream);
    preferRedundantAudio(this.audio);
    await this.describe(await this.connection.createOffer(), announce);
  }

  /** Новые адреса того же звонка: сеть сменилась, ключ шифрования прежний. */
  async restart(announce: Announce): Promise<void> {
    await this.describe(await this.connection.createOffer({ iceRestart: true }), announce);
  }

  /** Разобрать предложение; отвечать можно позже, когда откроется микрофон. */
  async consider(sdp: string): Promise<void> {
    await this.remember({ type: "offer", sdp });
    for (const transceiver of this.connection.getTransceivers()) {
      if (transceiver.receiver.track.kind === "audio") this.audio ??= transceiver;
      else this.video ??= transceiver;
    }
    if (sdp.includes("m=application")) this.openChannel();
  }

  async answer(announce: Announce, stream?: MediaStream): Promise<void> {
    if (stream) await this.attach(stream);
    await this.describe(await this.connection.createAnswer(), announce);
  }

  async accept(sdp: string): Promise<void> {
    await this.remember({ type: "answer", sdp });
  }

  /** Адрес собеседника; пришедший раньше описания ждёт его. */
  candidate(candidate: RTCIceCandidateInit): void {
    if (this.connection.remoteDescription === null) this.early.push(candidate);
    // Адрес прошлых переговоров после перезапуска уже не подходит — это не ошибка звонка.
    else void this.connection.addIceCandidate(candidate).catch(() => undefined);
  }

  async setCamera(track: MediaStreamTrack | null): Promise<void> {
    if (track) track.contentHint = "motion";
    await this.video?.sender.replaceTrack(track);
  }

  say(message: LinkMessage): void {
    if (this.channel?.readyState === "open") this.channel.send(JSON.stringify(message));
  }

  /** Видео не должно вытеснять голос на узком канале. */
  async limitVideo(): Promise<void> {
    const sender = this.video?.sender;
    if (!sender) return;
    const parameters = sender.getParameters();
    for (const encoding of parameters.encodings ?? []) encoding.maxBitrate = VIDEO_BITRATE;
    await sender.setParameters(parameters).catch(() => undefined);
  }

  close(): void {
    this.connection.onconnectionstatechange = null;
    this.connection.onicecandidate = null;
    this.connection.ontrack = null;
    this.connection.close();
  }

  private async describe(description: RTCSessionDescriptionInit, announce: Announce): Promise<void> {
    await announce(description.sdp ?? "");
    await this.connection.setLocalDescription(description);
  }

  private async remember(description: RTCSessionDescriptionInit): Promise<void> {
    await this.connection.setRemoteDescription(description);
    for (const candidate of this.early.splice(0)) this.candidate(candidate);
  }

  private async attach(stream: MediaStream): Promise<void> {
    if (this.audio) this.audio.direction = "sendrecv";
    if (this.video) this.video.direction = "sendrecv";
    await Promise.all([
      this.audio?.sender.replaceTrack(stream.getAudioTracks()[0] ?? null),
      this.setCamera(stream.getVideoTracks()[0] ?? null),
    ]);
  }

  private openChannel(): void {
    if (this.channel) return;
    // Номер канала известен обеим сторонам заранее: он открывается вместе с соединением.
    const channel = this.connection.createDataChannel("call", { negotiated: true, id: 0 });
    channel.onopen = () => this.events.opened();
    channel.onmessage = (event: MessageEvent<string>) => {
      const message = readMessage(event.data);
      if (message) this.events.message(message);
    };
    this.channel = channel;
  }
}

export function readMessage(data: unknown): LinkMessage | null {
  try {
    const value = JSON.parse(String(data)) as Partial<Record<string, unknown>>;
    if (value.type === "key" && typeof value.nonce === "string") return { type: "key", nonce: value.nonce };
    if (value.type !== "state") return null;
    return { type: "state", microphone: value.microphone === true, camera: value.camera === true };
  } catch {
    return null;
  }
}

/** Opus с повтором прошлых кадров (RED): речь остаётся разборчивой при потерях до четверти пакетов. */
function preferRedundantAudio(transceiver: RTCRtpTransceiver): void {
  const codecs = RTCRtpReceiver.getCapabilities?.("audio")?.codecs ?? [];
  const red = codecs.filter((codec) => codec.mimeType === "audio/red");
  if (red.length === 0 || typeof transceiver.setCodecPreferences !== "function") return;
  try {
    transceiver.setCodecPreferences([...red, ...codecs.filter((codec) => codec.mimeType !== "audio/red")]);
  } catch {
    // Браузер не принял порядок кодеков: останется его собственный.
  }
}
