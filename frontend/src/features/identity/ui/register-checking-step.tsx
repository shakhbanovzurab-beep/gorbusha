import { Button } from "@/components/ui/button";

import { LeaveActions } from "./register-parts";
import type { Translate } from "./register-step-meta";

export function CheckingStep({
  slow,
  leaving,
  onReload,
  onLeave,
  t,
}: {
  slow: boolean;
  leaving: boolean;
  onReload: () => void;
  onLeave: (to: string) => void;
  t: Translate;
}) {
  return (
    <div className="mt-10 flex flex-col items-center gap-6 py-8 text-center">
      <span className="relative grid size-24 place-items-center rounded-full bg-foreground">
        <span className="absolute inset-0 rounded-full bg-background/30 motion-safe:animate-ping" />
        <span className="size-10 rounded-full bg-background motion-safe:animate-pulse" />
      </span>
      {slow ? (
        <>
          <p aria-live="polite" className="max-w-sm text-muted-foreground text-sm leading-relaxed">
            {t("paid.slow")}
          </p>
          <Button className="h-12 rounded-full px-6 text-sm" onClick={onReload}>
            {t("paid.refresh")}
          </Button>
        </>
      ) : (
        <p aria-live="polite" className="max-w-sm text-muted-foreground text-sm leading-relaxed">
          {t("paid.description")}
        </p>
      )}
      <LeaveActions leaving={leaving} onLeave={onLeave} />
    </div>
  );
}
