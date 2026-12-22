import { describe, expect, it } from "vitest";

import { callOptions, callPath, callPhase } from "./call-display.js";
import { parsePushPayload } from "./safe-links.js";

const ID = "0b7f0f3e-6a86-4d4e-9d0a-3f0f2f8f7a11";
const NOW = 1_000_000;
const base = { body: "Входящий звонок", tag: `call:${ID}`, renotify: true, data: { url: "/app/messages?chat=c" } };
const payload = (phase: string, until: number | null = NOW + 60_000) => ({ call: { id: ID, phase, until } });
const at = { now: NOW, language: "ru-RU" };

describe("callOptions", () => {
  it("a ringing call stays on screen and offers to answer or decline", () => {
    const options = callOptions(payload("ringing"), base, at);
    expect(options).toMatchObject({ requireInteraction: true, renotify: true, data: { call: { phase: "ringing" } } });
    expect(options.actions).toEqual([
      { action: "answer", title: "Ответить" },
      { action: "decline", title: "Отклонить" },
    ]);
  });

  it("a ring that arrived late is shown as missed, with nothing to answer", () => {
    const options = callOptions(payload("ringing", NOW - 1), base, at);
    expect(options).toMatchObject({ body: "Пропущенный звонок", data: { call: { phase: "missed" } } });
    expect(options.actions).toBeUndefined();
  });

  it("a call answered elsewhere replaces the card silently", () => {
    expect(callOptions(payload("over"), base, at)).toMatchObject({ silent: true, renotify: false });
  });

  it("speaks English to everyone but Russian browsers, as the server does", () => {
    expect(callOptions(payload("ringing"), base, { now: NOW, language: "de" }).actions?.[0]?.title).toBe("Answer");
  });
});

it("a call without a deadline still rings", () => {
  expect(callPhase({ id: ID, phase: "ringing", until: null }, NOW)).toBe("ringing");
});

describe("callPath", () => {
  it("adds the chosen button only to a ringing call", () => {
    expect(callPath("/app/messages?chat=c&call=1", { call: { phase: "ringing" } }, "answer")).toContain("&answer=1");
    expect(callPath("/app/messages?chat=c", { call: { phase: "missed" } }, "answer")).toBe("/app/messages?chat=c");
    expect(callPath("/app/messages?chat=c&call=1", { call: { phase: "ringing" } }, "")).toBe(
      "/app/messages?chat=c&call=1",
    );
  });
});

describe("parsePushPayload", () => {
  const parse = (call: unknown) => parsePushPayload(JSON.stringify({ title: "Склад", url: "/app/messages", call }));

  it("keeps a well-formed call and drops anything else", () => {
    globalThis.self ??= globalThis as never;
    Object.defineProperty(globalThis, "location", { value: { origin: "https://gorbusha.test" }, configurable: true });
    const call = parse({ id: ID, phase: "ringing", expires_at: "2026-12-21T10:00:00+00:00" })?.call;
    expect(call).toEqual({ id: ID, phase: "ringing", until: Date.parse("2026-12-21T10:00:00Z") });
    expect(parse({ id: "../x", phase: "ringing" })?.call).toBeNull();
    expect(parse({ id: ID, phase: "hijacked" })?.call).toBeNull();
  });
});
