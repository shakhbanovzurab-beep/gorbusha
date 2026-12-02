import { cn } from "cn";
import { Check } from "lucide-react";

import { TOTAL_STEPS } from "../model/registration-state";
import { railLine, STEPS, stepLabel, type Translate } from "./register-step-meta";

/** The dark editorial half: wordmark, oversized statement, the step rail and the closing line. */
export function BrandPanel({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <aside className="relative isolate hidden overflow-hidden bg-foreground px-12 py-10 text-background lg:sticky lg:top-0 lg:flex lg:h-dvh lg:flex-col">
      <div
        aria-hidden="true"
        className="mask-[radial-gradient(ellipse_at_center,black_10%,transparent_72%)] absolute inset-0 -z-10 bg-[linear-gradient(to_right,var(--background)_1px,transparent_1px),linear-gradient(to_bottom,var(--background)_1px,transparent_1px)] bg-size-[64px_64px] opacity-10"
      />
      <div
        aria-hidden="true"
        className="absolute -end-40 top-1/3 -z-10 size-[30rem] rounded-full bg-background/5 blur-[110px]"
      />

      <div className="flex items-center justify-between">
        <span className="text-2xl uppercase tracking-[0.18em]" style={{ fontFamily: "var(--font-wordmark)" }}>
          {t("brand.name")}
        </span>
        <span className="text-[10px] text-background/35 uppercase tracking-[0.3em]">{t("brand.established")}</span>
      </div>

      <div className="mt-24">
        <h2
          className="text-[clamp(4.5rem,7vw,8rem)] uppercase leading-[0.82] tracking-[-0.01em]"
          style={{ fontFamily: "var(--font-wordmark)" }}
        >
          <span className="block">{t("brand.headline")}</span>
          <span className="mt-[0.08em] block text-transparent" style={{ WebkitTextStroke: "2px var(--background)" }}>
            {t("brand.headlineAccent")}
          </span>
        </h2>
      </div>

      <StepRail stepNumber={stepNumber} t={t} />

      <div className="mt-auto border-background/10 border-t pt-5">
        <div className="flex items-center gap-3 text-[10px] text-background/30 uppercase tracking-[0.26em]">
          <span className="size-1.5 rounded-full bg-background" />
          {t("brand.marquee")}
        </div>
      </div>
    </aside>
  );
}

function StepRail({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <ol className="mt-12 flex flex-col gap-3.5">
      {STEPS.map((step) => {
        const done = step.number < stepNumber;
        const current = step.number === stepNumber;
        return (
          <li
            key={step.id}
            aria-current={current ? "step" : undefined}
            className={cn("flex items-center gap-4 transition-opacity duration-500", !done && !current && "opacity-40")}
          >
            <span
              className={cn(
                "w-6 font-mono text-[10px] tabular-nums",
                current ? "text-background" : "text-background/50",
              )}
            >
              0{step.number}
            </span>
            <span className={cn("h-px flex-1 transition-colors duration-500", railLine(done, current))} />
            <span
              className={cn(
                "min-w-24 text-end text-[10px] uppercase tracking-[0.22em]",
                current ? "text-background" : "text-background/50",
              )}
            >
              {stepLabel(step.id, t)}
            </span>
            {done ? (
              <Check className="size-3 text-background" aria-hidden="true" />
            ) : (
              <span className={cn("size-1.5 rounded-full", current ? "bg-background" : "bg-background/20")} />
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function MobileHeader({ stepNumber, t }: { stepNumber: number; t: Translate }) {
  return (
    <div className="lg:hidden">
      <div className="flex items-center justify-between">
        <span className="text-lg uppercase tracking-[0.16em]" style={{ fontFamily: "var(--font-wordmark)" }}>
          {t("brand.name")}
        </span>
        <span className="font-mono text-[10px] text-muted-foreground uppercase tracking-[0.18em]">
          {t("step", { step: String(stepNumber), total: String(TOTAL_STEPS) })}
        </span>
      </div>
      <div className="mt-4 h-1 overflow-hidden rounded-full bg-border">
        <div
          className="h-full rounded-full bg-foreground transition-[width] duration-500 ease-out"
          style={{ width: `${(stepNumber / TOTAL_STEPS) * 100}%` }}
        />
      </div>
    </div>
  );
}

export function StepHeader({
  stepNumber,
  title,
  description,
  t,
}: {
  stepNumber: number;
  title: string;
  description: string;
  t: Translate;
}) {
  return (
    <header className="flex items-start justify-between gap-4">
      <div className="min-w-0">
        <p className="inline-flex items-center gap-2 text-[10px] text-muted-foreground uppercase tracking-[0.28em]">
          <span className="size-1.5 rounded-full bg-foreground" />
          {t("step", { step: String(stepNumber), total: String(TOTAL_STEPS) })}
        </p>
        <h1 className="mt-3 max-w-[14ch] font-semibold text-[clamp(2.2rem,4.6vw,3.6rem)] leading-[0.96] tracking-[-0.055em]">
          {title}
        </h1>
        {description ? (
          <p className="mt-4 max-w-md text-muted-foreground text-sm leading-relaxed">{description}</p>
        ) : null}
      </div>
      <span
        className="hidden select-none text-[clamp(4rem,7vw,6rem)] text-foreground/10 leading-none sm:block"
        style={{ fontFamily: "var(--font-wordmark)" }}
      >
        0{stepNumber}
      </span>
    </header>
  );
}
