import { type RemoteParticipant, Room, Track } from "livekit-client";

import { callApi } from "../api/call-api";
import type { BoardSession } from "../domain/board";
import {
  type CallSession,
  type CallSetup,
  type CallSnapshot,
  initialSnapshot,
  type VideoKind,
} from "../domain/call-session";
import { lastSeq, mergeChat } from "../domain/chat-log";
import type { Reaction } from "../domain/reactions";
import { roomMetadataOf } from "../domain/room-metadata";
import { LiveKitBoard } from "./livekit-board";
import { listenToRoom, startedAtOf } from "./livekit-call-events";
import { incoming, publishLobbyTracks, setOwnTrack } from "./livekit-media";
import { callPeopleOf } from "./livekit-people";
import { ReactionDesk } from "./livekit-reactions";
import { TrackStage } from "./livekit-tracks";

/*
 * Звонок на LiveKit (meetings A10). Видео подписывается только для плиток на сцене — остальные не стоят ни трафика,
 * ни ядра SFU (meetings §1.3); звук — от всех. Чат идёт через маршрут сервера и приходит пакетом `chat`,
 * реакции — пакетами `reaction`, рука — атрибутом участника, доска — своей сессией (A11b).
 */

// Уход не ждёт доску дольше 3 с: её последняя правка и картинка уходят, пока есть сеть.
const BOARD_WAIT_MS = 3_000;

export class LiveKitCall implements CallSession {
  private readonly room = new Room({ adaptiveStream: true, dynacast: true });
  private readonly listeners = new Set<() => void>();
  private readonly stage: TrackStage;
  private readonly reactions: ReactionDesk;
  private readonly topics = new Map<string, (payload: Uint8Array, from: string | undefined) => void>();
  private whiteboard: LiveKitBoard | undefined;
  private state: CallSnapshot;

  constructor(private readonly setup: CallSetup) {
    this.state = initialSnapshot(setup);
    this.stage = new TrackStage(this.room, setup.identity);
    this.reactions = new ReactionDesk((reactions) => this.update({ reactions }));
    listenToRoom(this.room, this.stage, {
      refresh: () => this.refresh(),
      receive: (payload, participant, topic) => this.receive(payload, participant, topic),
      reconnecting: () => this.update({ status: "reconnecting" }),
      reconnected: () => {
        this.update({ status: "connected" });
        void this.catchUp();
      },
      ended: (end) => {
        this.whiteboard?.end();
        this.update({ status: "ended", end });
      },
    });
  }

  /** Подключиться и опубликовать свои дорожки из лобби; выключенные — сразу заглушены. */
  async connect() {
    await this.room.connect(this.setup.livekit.url, this.setup.livekit.token, { autoSubscribe: false });
    // Люди звонка — сразу после подключения: публикация своих дорожек может занять время.
    this.refresh();
    await publishLobbyTracks(this.room.localParticipant, this.setup.media);
    for (const participant of this.room.remoteParticipants.values()) this.stage.subscribeAudio(participant);
    await this.room.startAudio();
    this.update({ status: "connected" });
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  snapshot = () => this.state;

  setMic = (on: boolean) => void this.toggle(Track.Source.Microphone, on);
  setCamera = (on: boolean) => void this.toggle(Track.Source.Camera, on);

  async setScreen(on: boolean) {
    const publication = await this.room.localParticipant.setScreenShareEnabled(on).catch(() => undefined);
    this.refresh();
    return on && publication !== undefined;
  }

  setHand(raised: boolean) {
    void this.room.localParticipant.setAttributes({ hand: raised ? new Date().toISOString() : "" });
  }

  react(emoji: Reaction) {
    const sent = this.reactions.send(emoji, this.setup.identity);
    if (sent) void this.room.localParticipant.publishData(sent, { reliable: false, topic: "reaction" });
    return sent !== null;
  }

  async sendChat(text: string) {
    const message = await callApi.say(this.roomId(), this.setup.roomPass, text, crypto.randomUUID());
    const sent = { ...message, sentAt: message.sent_at };
    this.update({ chat: mergeChat(this.state.chat, [sent]) });
  }

  lowerHandOf = (identity: string) => callApi.lowerHand(this.roomId(), identity);
  remove = (identity: string) => callApi.remove(this.roomId(), identity);
  leave = () => void this.settleBoard().then(() => this.room.disconnect());

  endForAll = async () => {
    try {
      await this.settleBoard();
      await callApi.end(this.roomId());
    } finally {
      // The SFU may already be deleting the room; the host still leaves the call locally.
      await this.room.disconnect();
      this.update({ status: "ended", end: "ended" });
    }
  };

  // Метка записи приходит всем через метаданные комнаты, когда сервер записи её поставит или снимет.
  setRecording = async (on: boolean) => {
    await (on ? callApi.startRecording(this.roomId()) : callApi.stopRecording(this.roomId()));
  };

  board(): BoardSession {
    this.whiteboard ??= new LiveKitBoard({
      room: this.room,
      roomId: () => this.roomId(),
      roomPass: this.setup.roomPass,
      nameOf: (identity) => this.state.people.find((person) => person.identity === identity)?.name ?? identity,
    });
    return this.whiteboard;
  }

  attach = (identity: string, kind: VideoKind, element: HTMLVideoElement | null) =>
    this.stage.attach(identity, kind, element);

  /** Пакеты своего топика — для того, что строится поверх звонка (трансляция, A12c). */
  onData(topic: string, listener: (payload: Uint8Array, from: string | undefined) => void) {
    this.topics.set(topic, listener);
    return () => this.topics.delete(topic);
  }

  private receive(payload: Uint8Array, participant: RemoteParticipant | undefined, topic: string | undefined) {
    const { chat, reaction } = incoming(payload, participant?.identity, topic);
    if (chat) this.update({ chat: mergeChat(this.state.chat, [chat]) });
    if (reaction) this.reactions.receive(reaction.emoji, reaction.from);
    if (topic) this.topics.get(topic)?.(payload, participant?.identity);
  }

  private async catchUp() {
    const page = await callApi
      .chatAfter(this.roomId(), this.setup.roomPass, lastSeq(this.state.chat))
      .catch(() => null);
    const missed = (page?.items ?? []).map((item) => ({ ...item, sentAt: item.sent_at }));
    this.update({ chat: mergeChat(this.state.chat, missed) });
  }

  private async settleBoard() {
    const waited = new Promise<void>((resolve) => window.setTimeout(resolve, BOARD_WAIT_MS));
    await Promise.race([this.whiteboard?.close(), waited]);
  }

  private async toggle(source: Track.Source, on: boolean) {
    await setOwnTrack(this.room.localParticipant, source, on);
    this.refresh();
  }

  private roomId() {
    const id = this.setup.roomId ?? roomMetadataOf(this.room.metadata)?.roomId;
    if (!id) throw new Error("room id is unknown until the room's metadata arrives");
    return id;
  }

  private refresh() {
    const metadata = roomMetadataOf(this.room.metadata);
    const { localParticipant, remoteParticipants } = this.room;
    const people = callPeopleOf(localParticipant, remoteParticipants.values(), metadata?.owner ?? null);
    this.update({ people, marks: metadata?.marks ?? this.state.marks, startedAt: startedAtOf(this.room) });
  }

  private update(change: Partial<CallSnapshot>) {
    if (this.state.status === "ended" && change.status !== "ended") return;
    this.state = { ...this.state, ...change };
    for (const listener of this.listeners) listener();
  }
}
