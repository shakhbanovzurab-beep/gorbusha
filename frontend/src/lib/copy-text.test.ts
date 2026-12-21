import { afterEach, describe, expect, it, vi } from "vitest";

import { copyTextWhenReady, setCopyTransform } from "./copy-text";

class FakeClipboardItem {
  constructor(readonly items: Record<string, Promise<Blob>>) {}
}

function stubBrowser(write: (items: FakeClipboardItem[]) => Promise<void>) {
  vi.stubGlobal("window", { isSecureContext: true });
  vi.stubGlobal("navigator", { clipboard: { write, writeText: vi.fn() } });
  vi.stubGlobal("ClipboardItem", FakeClipboardItem);
}

afterEach(() => {
  vi.unstubAllGlobals();
  setCopyTransform(null);
});

describe("copyTextWhenReady", () => {
  it("starts the clipboard write at once and fills it with the text when it arrives", async () => {
    const written: FakeClipboardItem[][] = [];
    stubBrowser(async (items) => {
      written.push(items);
    });
    let resolve: (text: string) => void = () => undefined;
    const pending = new Promise<string>((done) => {
      resolve = done;
    });

    const copying = copyTextWhenReady(pending);
    expect(written).toHaveLength(1);
    resolve("https://gorbusha.tech/v1/invoices/token");
    await copying;

    const blob = await written[0]?.[0]?.items["text/plain"];
    expect(await blob?.text()).toBe("https://gorbusha.tech/v1/invoices/token");
  });

  it("fails when the text never comes, so the caller can say so", async () => {
    stubBrowser(async (items) => {
      await items[0]?.items["text/plain"];
    });
    await expect(copyTextWhenReady(Promise.reject(new Error("offline")))).rejects.toThrow("offline");
  });
});
