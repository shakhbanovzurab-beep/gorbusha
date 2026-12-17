import { describe, it } from "vitest";

import { speakerNameOf, voiceOf } from "./meeting-page";
import assert from "node:assert/strict";

describe("voiceOf", () => {
  it("names nobody when the line has no voice", () => {
    assert.deepEqual(voiceOf(null, []), { kind: "unknown" });
  });

  it("takes voice 0 of a live meeting as the owner's, and numbers the rest from 1", () => {
    assert.deepEqual(voiceOf(0, []), { kind: "owner", idx: 0 });
    assert.deepEqual(voiceOf(2, []), { kind: "number", n: 3, idx: 2 });
  });

  it("finds the owner of a recording by the speaker's role", () => {
    const speakers = [
      { idx: 0, role: "speaker", talkMs: 1_000 },
      { idx: 1, role: "owner", talkMs: 2_000 },
    ];

    assert.deepEqual(voiceOf(1, speakers), { kind: "owner", idx: 1 });
    assert.deepEqual(voiceOf(0, speakers), { kind: "number", n: 1, idx: 0 });
  });

  it("numbers every voice of a recording where the owner wasn't recognised", () => {
    const speakers = [{ idx: 0, role: "speaker", talkMs: 1_000 }];

    assert.deepEqual(voiceOf(0, speakers), { kind: "number", n: 1, idx: 0 });
  });

  it("gives a voice the name the person chose, if any", () => {
    const speakers = [
      { idx: 0, role: "owner", name: " Иван Петров ", talkMs: 1_000 },
      { idx: 1, role: "numbered", name: null, talkMs: 2_000 },
    ];

    assert.equal(speakerNameOf(voiceOf(0, speakers), speakers), "Иван Петров");
    assert.equal(speakerNameOf(voiceOf(1, speakers), speakers), null);
  });
});
