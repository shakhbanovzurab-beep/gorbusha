import { expect, test } from "vitest";

import { testChat, testMessage } from "../model/test-chat";
import { visibleChats } from "./chat-order";

const chats = [
  testChat({ id: "old", name: "Альфа", lastMessage: testMessage(1) }),
  testChat({ id: "new", name: "Бета", lastMessage: testMessage(3) }),
  testChat({ id: "pinned", name: "Гамма", pinned: true, lastMessage: testMessage(2) }),
  testChat({ id: "empty", name: "Дельта", lastMessage: undefined }),
];

test("закреплённая беседа первая, остальные по времени, пустая последняя", () => {
  expect(visibleChats(chats, " ").map((chat) => chat.id)).toEqual(["pinned", "new", "old", "empty"]);
});

test("поиск оставляет только подходящие беседы", () => {
  expect(visibleChats(chats, "альф").map((chat) => chat.id)).toEqual(["old"]);
});
