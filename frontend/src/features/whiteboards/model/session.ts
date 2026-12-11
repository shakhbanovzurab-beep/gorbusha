"use client";

import { accessToken } from "@/features/identity/model/session";

import { whiteboardsApi } from "../api/whiteboards-api";
import type { BoardMessage, Scene } from "../domain/contract";
import { SceneSaver } from "./saver";
import {
  CURSOR_MS,
  changedElements,
  changedFiles,
  mergeScene,
  PATCH_MS,
  type SessionState,
  seen,
  uniquePeople,
} from "./scene";

export class WhiteboardSession {
  private ws: WebSocket | null = null;
  private version = 0;
  private latest: Scene = { elements: [], files: {}, version: 0, updated_at: null };
  private sent = new Map<string, number>();
  private sentFiles = new Set<string>();
  private patchTimer: number | undefined;
  private lastCursor = 0;
  private self = "";
  // Сессия закрыта: поздний ответ start() уже не открывает сокет, иначе он живёт после ухода с доски.
  private closed = false;
  private state: SessionState = { save: "loading", self: "", people: [], cursors: [] };
  private readonly stateListeners = new Set<() => void>();
  private readonly remoteListeners = new Set<(scene: Scene) => void>();
  private readonly saver: SceneSaver;

  constructor(
    private readonly boardId: string,
    private readonly accountId: string | null,
  ) {
    this.saver = new SceneSaver(boardId, {
      latest: () => this.latest,
      version: () => this.version,
      adopt: (scene) => this.adopt(scene),
      saved: (version) => this.saved(version),
      report: (save) => this.update({ save }),
    });
  }

  subscribe = (listener: () => void) => {
    this.stateListeners.add(listener);
    return () => this.stateListeners.delete(listener);
  };

  snapshot = () => this.state;

  onRemote(listener: (scene: Scene) => void) {
    this.remoteListeners.add(listener);
    return () => this.remoteListeners.delete(listener);
  }

  async start(): Promise<Scene> {
    this.update({ save: "loading" });
    const scene = await whiteboardsApi.scene(this.boardId);
    this.adopt(scene);
    this.open();
    this.update({ save: "saved" });
    return scene;
  }

  change(scene: Scene) {
    this.latest = scene;
    this.queuePatch();
    this.update({ save: "saving" });
    this.saver.schedule();
  }

  pointer(x: number, y: number) {
    const now = Date.now();
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN || now - this.lastCursor < CURSOR_MS) return;
    this.lastCursor = now;
    this.ws.send(JSON.stringify({ type: "cursor", x, y }));
  }

  close() {
    this.closed = true;
    window.clearTimeout(this.patchTimer);
    this.flushPatch();
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "bye" }));
      this.ws.close();
    }
    this.ws = null;
    void this.saver.flush();
  }

  private open() {
    const token = accessToken();
    if (this.closed || !token) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/v1/whiteboards/${this.boardId}/live`);
    this.ws = ws;
    ws.onopen = () => ws.send(JSON.stringify({ type: "hello", v: 1, token, account_id: this.accountId }));
    ws.onmessage = (event) => this.receive(event.data);
    ws.onclose = () => {
      this.ws = null;
      if (this.state.save !== "failed") this.update({ people: [], cursors: [] });
    };
  }

  private receive(raw: string) {
    let message: BoardMessage;
    try {
      message = JSON.parse(raw) as BoardMessage;
    } catch {
      return;
    }
    if (message.type === "hello") {
      this.self = message.user_id;
      this.update({ self: message.user_id });
    } else if (message.type === "presence") this.update({ people: uniquePeople(message.people) });
    else if (message.type === "joined") this.join(message.user_id, message.name);
    else if (message.type === "left") this.leave(message.user_id);
    else if (message.type === "cursor") this.cursor(message);
    else if (message.type === "patch" || message.type === "scene") {
      if (message.from !== this.self) this.merge(message.elements, message.files);
    } else if (message.type === "saved") {
      this.version = Math.max(this.version, message.version);
      if (message.from !== this.self) this.update({ save: "saved" });
    }
  }

  private join(userId: string, name: string) {
    if (this.state.people.some((person) => person.user_id === userId)) return;
    this.update({ people: [...this.state.people, { user_id: userId, name }] });
  }

  private leave(userId: string) {
    this.update({
      people: this.state.people.filter((person) => person.user_id !== userId),
      cursors: this.state.cursors.filter((cursor) => cursor.identity !== userId),
    });
  }

  private cursor(message: { x: number; y: number; from: string }) {
    const name = this.state.people.find((person) => person.user_id === message.from)?.name ?? "";
    this.update({
      cursors: [
        ...this.state.cursors.filter((cursor) => cursor.identity !== message.from),
        { identity: message.from, name, x: message.x, y: message.y },
      ],
    });
  }

  private merge(elements: Record<string, unknown>[], files: Record<string, unknown>) {
    this.latest = mergeScene(this.latest, elements, files, this.version);
    seen(elements, Object.keys(files), this.sent, this.sentFiles);
    for (const listener of this.remoteListeners) listener(this.latest);
  }

  private adopt(scene: Scene) {
    this.version = scene.version;
    this.latest = scene;
    seen(scene.elements, Object.keys(scene.files), this.sent, this.sentFiles);
  }

  private queuePatch() {
    if (this.patchTimer !== undefined) return;
    this.patchTimer = window.setTimeout(() => this.flushPatch(), PATCH_MS);
  }

  private flushPatch() {
    window.clearTimeout(this.patchTimer);
    this.patchTimer = undefined;
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    const elements = changedElements(this.latest, this.sent);
    const files = changedFiles(this.latest, this.sentFiles);
    if (elements.length === 0 && files.length === 0) return;
    this.ws.send(JSON.stringify({ type: "patch", elements, files }));
    seen(
      elements,
      files.map((file) => String(file.id)),
      this.sent,
      this.sentFiles,
    );
  }

  private saved(version: number) {
    this.version = version;
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "saved", version }));
    }
  }

  private update(change: Partial<SessionState>) {
    this.state = { ...this.state, ...change };
    for (const listener of this.stateListeners) listener();
  }
}
