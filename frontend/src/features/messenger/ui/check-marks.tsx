// Галочки доставки в одной сетке 18×12: двойная — две одинаковые одинарные со сдвигом, без
// укороченной задней, как у иконки lucide.
const CHECK = "M1.5 6.5 4.75 9.75 11 2.5";
const SHIFTED = "M6.5 6.5 9.75 9.75 16 2.5";

/** One check: the message reached the server. */
export function SingleCheck({ label }: { label: string }) {
  return (
    <svg viewBox="0 0 18 12" className="h-3 w-[1.125rem] shrink-0" role="img" aria-label={label}>
      <path
        d={CHECK}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Two equal checks: the other side has read the message. */
export function DoubleCheck({ label }: { label: string }) {
  return (
    <svg viewBox="0 0 18 12" className="h-3 w-[1.125rem] shrink-0" role="img" aria-label={label}>
      <path
        d={CHECK}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d={SHIFTED}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
