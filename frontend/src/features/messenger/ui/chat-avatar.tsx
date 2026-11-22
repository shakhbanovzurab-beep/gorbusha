import { cn } from "cn";

const PALETTES = [
  "from-sky-500 to-blue-600",
  "from-violet-500 to-purple-600",
  "from-emerald-500 to-teal-600",
  "from-amber-500 to-orange-600",
  "from-rose-500 to-pink-600",
  "from-cyan-500 to-sky-600",
  "from-fuchsia-500 to-pink-600",
  "from-lime-500 to-emerald-600",
];

const paletteOf = (name: string) =>
  PALETTES[[...name].reduce((sum, character) => sum + character.charCodeAt(0), 0) % PALETTES.length];

const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter((part) => /\p{L}/u.test(part[0] ?? ""))
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();

/** A store's gradient avatar with an online dot, in the chat list and the chat header. */
export function ChatAvatar({ name, online, className }: { name: string; online: boolean; className?: string }) {
  return (
    <span
      className={cn(
        "relative flex size-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br font-medium text-white text-xs",
        paletteOf(name),
        className,
      )}
      aria-hidden="true"
    >
      {initialsOf(name)}
      {online ? (
        <span className="absolute end-0 bottom-0 size-3 rounded-full border-2 border-card bg-emerald-500" />
      ) : null}
    </span>
  );
}
