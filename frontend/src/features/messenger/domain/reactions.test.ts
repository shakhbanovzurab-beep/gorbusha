import { expect, it } from "vitest";

import { hasReactions, reactionsOf } from "./reactions";
import type { Message } from "./types";

const message = (reactions?: Record<string, number>): Message => ({
  id: "m",
  from: "them",
  at: 0,
  kind: "text",
  text: "привет",
  reactions,
});

it("показывает поставленные реакции и не считает снятые", () => {
  expect(reactionsOf(message({ "👍": 2, "❤️": 0 }))).toEqual([["👍", 2]]);
  expect(hasReactions(message({ "👍": 1 }))).toBe(true);
  expect(hasReactions(message({ "👍": 0 }))).toBe(false);
  expect(hasReactions(message())).toBe(false);
});
