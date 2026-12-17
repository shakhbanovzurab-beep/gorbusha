import { describe, it } from "vitest";

import { FALLBACK_MIND_MAP_PALETTE, mindMapFileName, mindMapSvg, wrapMindMapLabel } from "./mind-map-export";
import assert from "node:assert/strict";

describe("mind map export", () => {
  it("wraps a long label into at most two lines and escapes markup", () => {
    assert.deepEqual(wrapMindMapLabel("Запуск приложения"), ["Запуск приложения"]);
    assert.equal(wrapMindMapLabel("Очень длинное название темы встречи с подробностями").length, 2);
    assert.match(wrapMindMapLabel("Очень длинное название темы встречи с подробностями")[1], /…$/);
    const { svg } = mindMapSvg(
      { label: "A < B & C", children: [] },
      { rtl: false, palette: FALLBACK_MIND_MAP_PALETTE, title: "Map & <title>" },
    );
    assert.match(svg, /A &lt; B &amp; C/);
    assert.match(svg, /<title>Map &amp; &lt;title&gt;<\/title>/);
    assert.doesNotMatch(svg, /foreignObject/);
  });

  it("makes a safe file name from the note title", () => {
    assert.equal(mindMapFileName('План: "запуск" / Q4?', "png"), "План запуск Q4.png");
    assert.equal(mindMapFileName("   ", "svg"), "mind-map.svg");
  });
});
