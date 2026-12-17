import { describe, expect, it } from "vitest";

import { draftFor, joinQuote, paragraphs, splitQuote } from "./compose";
import { ownImageOrigins, policy, textDocumentHtml } from "./html-frame";
import { dayGroupOf } from "./mail-dates";
import { initialOf, parseAddresses } from "./people";
import { triageOf, urgencyOf } from "./reading-codes";
import type { MailDetail } from "./types";

const message = (patch: Partial<MailDetail> = {}): MailDetail => ({
  id: "m1",
  folder_id: "f1",
  thread_key: "t1",
  subject: "Поставка 😀",
  from_name: "Анна",
  from_address: "anna@example.com",
  to: [{ name: "", address: "shop@gorbusha.tech" }],
  cc: [{ name: "Пётр", address: "petr@example.com" }],
  sent_at: "2026-12-14T10:00:00Z",
  snippet: "",
  seen: true,
  starred: false,
  answered: false,
  has_attachments: false,
  labels: [],
  thread_size: 1,
  thread_unread: 0,
  triage: null,
  urgency: null,
  folder_role: "inbox",
  body_text: "Привет <b>",
  html: null,
  remote_images: 0,
  attachments: [],
  inline_origins: [],
  ...patch,
});

describe("people", () => {
  it("takes a whole emoji or letter as the initial, never half a surrogate pair", () => {
    expect(initialOf("👨‍👩‍👧 Семья", "x@y.z")).toBe("👨‍👩‍👧");
    expect(initialOf("", "anna@example.com")).toBe("A");
    expect(initialOf("ёлка", "x@y.z")).toBe("Ё");
  });

  it("reads typed and pasted addresses, keeping the wrong ones for correction", () => {
    expect(parseAddresses("Anna <Anna@Example.com>, bob@x.io; not-an-email")).toEqual({
      valid: ["anna@example.com", "bob@x.io"],
      invalid: ["not-an-email"],
    });
  });
});

describe("compose", () => {
  it("replies to the sender and keeps the quote out of the editor", () => {
    const draft = draftFor("reply_all", message(), "shop@gorbusha.tech", () => "вчера, Анна:");
    expect(draft.to).toEqual(["anna@example.com"]);
    expect(draft.cc).toEqual(["petr@example.com"]);
    expect(draft.subject).toBe("Re: Поставка 😀");
    const { own, quote } = splitQuote(paragraphs("Да, подтверждаю") + draft.html);
    expect(own).toBe("<p>Да, подтверждаю</p>");
    expect(quote).toContain('<blockquote type="cite">');
    expect(quote).toContain("Привет &lt;b&gt;");
    expect(joinQuote(own, quote)).toBe(own + quote);
  });

  it("forwards with the subject prefix once", () => {
    expect(draftFor("forward", message({ subject: "Fwd: Счёт" }), "", () => "").subject).toBe("Fwd: Счёт");
  });
});

describe("html frame", () => {
  it("escapes plain text and links its addresses", () => {
    expect(textDocumentHtml("<script> https://a.b/c")).toContain('&lt;script&gt; <a href="https://a.b/c">');
  });

  it("keeps quotes inside a linkified URL from breaking out of its href attribute", () => {
    const html = textDocumentHtml('https://x.test/" onmouseover="alert(1)');
    expect(html).toContain('href="https://x.test/&quot;"');
    expect(html).not.toContain('href="https://x.test/" onmouseover=');
    expect(html).toContain("onmouseover=&quot;alert(1)");
  });

  it("allows inline pictures only from the message's own server-provided origins", () => {
    const sources = ["https://bucket.test/mail/a?X-Amz-Signature=ok", "https://tracker.test/p?X-Amz-Signature=spoof"];
    const own = ownImageOrigins(sources, ["https://bucket.test"]);
    const csp = policy(false, own);
    expect(csp).toContain("img-src data: https://bucket.test");
    expect(csp).not.toContain("tracker.test");
  });
});

describe("codes and dates", () => {
  it("narrows unknown codes to safe defaults", () => {
    expect(triageOf("needs_you")).toBe("needs_you");
    expect(triageOf("other")).toBe("fyi");
    expect(urgencyOf(null)).toBe("low");
  });

  it("groups the list by day", () => {
    const now = new Date(2026, 11, 14, 12);
    expect(dayGroupOf(new Date(2026, 11, 14, 8).toISOString(), now)).toBe("today");
    expect(dayGroupOf(new Date(2026, 11, 13, 23).toISOString(), now)).toBe("yesterday");
    expect(dayGroupOf(new Date(2026, 10, 2).toISOString(), now)).toBe("earlier");
  });
});
