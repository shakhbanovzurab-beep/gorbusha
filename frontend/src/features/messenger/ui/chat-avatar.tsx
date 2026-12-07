import { cn } from "cn";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";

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

/** A counterpart's uploaded avatar, or its gradient initials, with an online dot. */
export function ChatAvatar({
  name,
  online,
  src,
  className,
}: {
  name: string;
  online: boolean;
  src?: string | null;
  className?: string;
}) {
  return (
    <span className={cn("relative inline-flex size-10 shrink-0", className)} aria-hidden="true">
      <Avatar className="size-full">
        {src ? <AvatarImage src={src} alt="" className="object-cover" /> : null}
        <AvatarFallback className={cn("bg-gradient-to-br font-medium text-white text-xs", paletteOf(name))}>
          {initialsOf(name)}
        </AvatarFallback>
      </Avatar>
      {online ? (
        <span className="absolute end-0 bottom-0 size-3 rounded-full border-2 border-card bg-emerald-500" />
      ) : null}
    </span>
  );
}
