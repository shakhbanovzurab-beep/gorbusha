import { describe, expect, it } from "vitest";

import { forwardCompose, replyAllCompose, replyCompose } from "./compose";
import type { Mail } from "./mail";

const mail: Mail = {
  id: "m1",
  accountId: 1,
  from: { name: "Анна", email: "anna@example.com" },
  to: [
    { name: "Я", email: "me@x-trajectory.ru" },
    { name: "Пётр", email: "petr@example.com" },
  ],
  cc: [{ name: "Оля", email: "olga@example.com" }],
  subject: "Счёт за март",
  body: "Строка 1\nСтрока 2",
  receivedAt: "2026-03-01T10:00:00Z",
  folder: "inbox",
  isRead: true,
  isPinned: false,
  isPriority: false,
  labels: [],
};

describe("compose drafts", () => {
  it("replies to the sender and quotes the message", () => {
    const draft = replyCompose(mail);
    expect(draft.to).toBe("anna@example.com");
    expect(draft.subject).toBe("Re: Счёт за март");
    expect(draft.text).toContain("> Строка 1\n> Строка 2");
  });

  it("replies to everyone without the account itself", () => {
    const draft = replyAllCompose(mail, "me@x-trajectory.ru");
    expect(draft.to).toBe("anna@example.com, petr@example.com");
    expect(draft.cc).toBe("olga@example.com");
  });

  it("forwards the body under a Fwd subject", () => {
    const draft = forwardCompose(mail);
    expect(draft.to).toBe("");
    expect(draft.subject).toBe("Fwd: Счёт за март");
    expect(draft.text).toContain("Строка 2");
  });
});
