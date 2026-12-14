/** How an emoji-only message is drawn: one is large, two or three medium, more is plain text. */
export type EmojiScale = "large" | "medium";

const PICTOGRAPH = /\p{Extended_Pictographic}/u;
const FLAG = /^\p{Regional_Indicator}{2}$/u;
const KEYCAP = "⃣";
const SPACE = /\s+/gu;
// Больше этого числа графем сообщение уже не «только эмодзи» для размера; дальше не считаем.
const COUNTED = 4;

let segmenter: Intl.Segmenter | null = null;

function graphemes(text: string): string[] {
  segmenter ??= new Intl.Segmenter(undefined, { granularity: "grapheme" });
  return Array.from(segmenter.segment(text), (part) => part.segment);
}

/** One user-perceived character that is an emoji: a pictograph, a flag or a keycap. */
export function isEmojiGrapheme(grapheme: string): boolean {
  return PICTOGRAPH.test(grapheme) || FLAG.test(grapheme) || grapheme.includes(KEYCAP);
}

/** The number of emoji in a text made only of emoji and spaces; 0 when anything else is there. */
export function emojiCount(text: string): number {
  const compact = text.replace(SPACE, "");
  if (compact === "" || compact.length > 64) return 0;
  const parts = graphemes(compact);
  return parts.every(isEmojiGrapheme) ? parts.length : 0;
}

/** The scale of an emoji-only text, or null when it is drawn as ordinary text. */
export function emojiScale(text: string): EmojiScale | null {
  const count = emojiCount(text);
  if (count === 1) return "large";
  if (count >= 2 && count < COUNTED) return "medium";
  return null;
}
