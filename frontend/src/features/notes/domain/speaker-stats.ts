import { transcriptCues } from "./transcript-cues";
import type { TranscriptDocument } from "./types";

export interface SpeakerStat {
  speaker: string;
  speakerIdx: number | null;
  /** Seconds the speaker held the floor. */
  seconds: number;
  /** Share of all talk time, rounded to whole percent. */
  percent: number;
  /** How many transcript lines are theirs. */
  lines: number;
}

/** Who talked and how much, the biggest share first. */
export function speakerStats(note: Pick<TranscriptDocument, "transcript" | "durationMinutes">): SpeakerStat[] {
  const bySpeaker = new Map<string, { speaker: string; speakerIdx: number | null; seconds: number; lines: number }>();
  const cues = transcriptCues(note);
  for (const [index, cue] of cues.entries()) {
    const speakerIdx = note.transcript[index]?.speakerIdx ?? null;
    const key = speakerIdx === null ? `name:${cue.speaker}` : `idx:${speakerIdx}`;
    const stat = bySpeaker.get(key) ?? { speaker: cue.speaker, speakerIdx, seconds: 0, lines: 0 };
    stat.seconds += cue.end - cue.start;
    stat.lines += 1;
    bySpeaker.set(key, stat);
  }
  const total = [...bySpeaker.values()].reduce((sum, stat) => sum + stat.seconds, 0);
  return [...bySpeaker.values()]
    .map((stat) => ({ ...stat, percent: total ? Math.round((stat.seconds / total) * 100) : 0 }))
    .toSorted((a, b) => b.seconds - a.seconds);
}
