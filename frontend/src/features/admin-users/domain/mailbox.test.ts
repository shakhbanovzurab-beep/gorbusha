import { describe, expect, it } from "vitest";

import { mailboxNameProblem, mailboxSummary, openingProblem } from "./mailbox";

describe("mailboxNameProblem", () => {
  it("принимает пустое имя и имена по правилу бэкенда", () => {
    for (const name of ["", "sales", "sales.techno", "shop_1", "a-b"]) expect(mailboxNameProblem(name)).toBeNull();
  });

  it("отклоняет кириллицу, края с точкой или дефисом, двойную точку и одну букву", () => {
    for (const name of ["продажи", ".sales", "sales-", "a..b", "s", "has space"])
      expect(mailboxNameProblem(name)).not.toBeNull();
  });
});

describe("mailboxSummary", () => {
  it("называет подключённый ящик", () => {
    const summary = mailboxSummary({ address: "sales@gorbusha.tech", status: "ready", error: null });
    expect(summary).toBe("Ящик sales@gorbusha.tech создан и подключён.");
  });

  it("предупреждает, что отправка недоступна, когда закрыт SMTP", () => {
    const summary = mailboxSummary({ address: "sales@gorbusha.tech", status: "ready", error: "smtp_unreachable" });
    expect(summary).toContain("отправка пока недоступна");
  });

  it("говорит, что ящик не создан, и молчит без почты", () => {
    expect(mailboxSummary({ address: null, status: "failed", error: "provider_unreachable" })).toContain("не создан");
    expect(mailboxSummary(null)).toBeNull();
  });
});

describe("openingProblem", () => {
  it("знает отказы по ящику и молчит о неизвестном коде", () => {
    expect(openingProblem("mailbox_taken")).toContain("уже существует");
    expect(openingProblem("something_new")).toBeNull();
    expect(openingProblem(null)).toBeNull();
  });
});
