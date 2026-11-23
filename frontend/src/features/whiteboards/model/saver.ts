import { ApiError } from "@/lib/api/errors";

import { whiteboardsApi } from "../api/whiteboards-api";
import type { Scene } from "../domain/contract";
import { RETRY_MS, SAVE_MS, type SaveState } from "./scene";

type Port = {
  latest: () => Scene;
  version: () => number;
  adopt: (scene: Scene) => void;
  saved: (version: number) => void;
  report: (state: SaveState) => void;
};

export class SceneSaver {
  private pending = false;
  private saving = false;
  private timer: number | undefined;
  private retry: number | undefined;

  constructor(
    private readonly boardId: string,
    private readonly port: Port,
  ) {}

  schedule() {
    this.pending = true;
    this.port.report("saving");
    this.wait(SAVE_MS);
  }

  async flush() {
    window.clearTimeout(this.timer);
    window.clearTimeout(this.retry);
    if (this.saving || !this.pending) return;
    this.saving = true;
    const scene = this.port.latest();
    this.pending = false;
    try {
      const saved = await whiteboardsApi.save(this.boardId, {
        elements: scene.elements,
        files: scene.files,
        version: this.port.version(),
      });
      this.port.saved(saved.version);
      this.port.report(this.pending ? "saving" : "saved");
    } catch (error) {
      if (error instanceof ApiError && error.code === "scene_too_large") {
        this.port.report("too_large");
        return;
      }
      if (error instanceof ApiError && error.code === "scene_stale") {
        this.port.adopt(await whiteboardsApi.scene(this.boardId));
        this.pending = true;
      } else {
        this.port.report("failed");
        this.retry = window.setTimeout(() => {
          this.pending = true;
          void this.flush();
        }, RETRY_MS);
      }
    } finally {
      this.saving = false;
    }
    if (this.pending) this.wait(SAVE_MS);
  }

  stop() {
    window.clearTimeout(this.timer);
    window.clearTimeout(this.retry);
  }

  private wait(ms: number) {
    window.clearTimeout(this.timer);
    this.timer = window.setTimeout(() => void this.flush(), ms);
  }
}
