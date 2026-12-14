import { describe, expect, it, vi } from "vitest";

import type { Chat } from "../domain/types";
import type { MessengerState } from "./state";
import { transcribe } from "./transcripts";
import { contentOf } from "./wire";

vi.mock("../api/messaging-api", () => ({
  transcribeMessage: vi.fn(async () => ({ text: "Привет, это голосовое.", language: "ru" })),
}));

describe("a recording's text", () => {
  it("lands on its message only", async () => {
    let state = {
      chats: [
        {
          id: "chat-1",
          messages: [
            { id: "m-1", kind: "audio", url: "https://s3.test/a.m4a", duration: 3, from: "them", at: 1 },
            { id: "m-2", kind: "text", text: "Привет", from: "them", at: 2 },
          ],
        },
      ],
    } as unknown as MessengerState;
    const set = (change: unknown) => {
      const patch =
        typeof change === "function" ? (change as (s: MessengerState) => Partial<MessengerState>)(state) : change;
      state = { ...state, ...(patch as Partial<MessengerState>) };
    };

    expect(await transcribe(set, () => state, "chat-1", "m-1")).toBe("Привет, это голосовое.");
    const [voice, text] = (state.chats[0] as Chat).messages;
    expect(voice).toMatchObject({ transcript: "Привет, это голосовое." });
    expect(text).not.toHaveProperty("transcript");
  });

  it("comes with the message when the other side made it", () => {
    const content = contentOf({ kind: "video_note", body: { duration: 4, transcript: "Видео" }, attachments: [] });
    expect(content).toMatchObject({ kind: "videoNote", transcript: "Видео" });
  });
});
