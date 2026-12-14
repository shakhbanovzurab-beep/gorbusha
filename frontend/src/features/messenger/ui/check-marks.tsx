// Галочки доставки как в Telegram, в одной сетке 18×12. Длинные штрихи обеих галочек равны и
// параллельны; короткий штрих передней укорочен и обрывается перед длинным штрихом задней.
const BACK = "M1.2 6.6 4.6 10 11.4 2.2";
const FRONT = "M7.2 8.4 8.8 10 15.6 2.2";

function Mark({ label, paths }: { label: string; paths: readonly string[] }) {
  return (
    <svg viewBox="0 0 18 12" className="h-3 w-[1.125rem] shrink-0" role="img" aria-label={label}>
      {paths.map((path) => (
        <path
          key={path}
          d={path}
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ))}
    </svg>
  );
}

const ONE = [BACK] as const;
const TWO = [BACK, FRONT] as const;

/** One check: the message reached the server. */
export function SingleCheck({ label }: { label: string }) {
  return <Mark label={label} paths={ONE} />;
}

/** Two checks: the other side has read the message. */
export function DoubleCheck({ label }: { label: string }) {
  return <Mark label={label} paths={TWO} />;
}
