import { describe, expect, it } from "vitest";

import { WAVEFORM_TOP, waveformFromBody, waveformOf } from "./waveform";

describe("the voice message's waveform", () => {
  it("follows the loudness of the recording", () => {
    const samples = new Float32Array(400);
    samples.fill(0.5, 300, 400);
    samples.fill(0.1, 0, 100);
    const bars = waveformOf(samples, 4);
    expect(bars).toEqual([Math.round(0.2 * WAVEFORM_TOP), 0, 0, WAVEFORM_TOP]);
  });

  it("is flat for silence and for no samples", () => {
    expect(waveformOf(new Float32Array(100), 3)).toEqual([0, 0, 0]);
    expect(waveformOf(new Float32Array(0), 2)).toEqual([0, 0]);
  });

  it("reads only a well-formed stored waveform", () => {
    expect(waveformFromBody([0, 15, 31])).toEqual([0, 15, 31]);
    expect(waveformFromBody([0, 40])).toBeNull();
    expect(waveformFromBody("x")).toBeNull();
    expect(waveformFromBody([])).toBeNull();
  });
});
