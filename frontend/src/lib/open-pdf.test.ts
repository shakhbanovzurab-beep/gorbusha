import { describe, expect, it } from "vitest";

import { type DocumentLinkRequest, linkToShare } from "./open-pdf";

const URL = "https://gorbusha.tech/v1/invoices/token";
const EXPIRES = "2026-12-24T12:00:00Z";

describe("linkToShare", () => {
  it("asks for the short link and copies it", async () => {
    const asked: DocumentLinkRequest[] = [];
    const text = await linkToShare(async (request) => {
      asked.push(request);
      return { url: URL, expires_at: EXPIRES, short_url: "https://clck.ru/3Abc" };
    });

    expect(asked).toEqual([{ short: true }]);
    expect(text).toBe("https://clck.ru/3Abc");
  });

  it("copies the full link when the shortener gave none", async () => {
    expect(await linkToShare(async () => ({ url: URL, expires_at: EXPIRES, short_url: null }))).toBe(URL);
  });
});
