import { CloudAlert, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

/** The place of a list that is still on its way. */
export function ListLoading({ label }: { label: string }) {
  return (
    <div className="flex flex-col gap-2" aria-busy="true">
      <span className="sr-only" role="status">
        {label}
      </span>
      <Skeleton className="h-16 rounded-xl" />
      <Skeleton className="h-16 rounded-xl" />
      <Skeleton className="h-16 rounded-xl" />
    </div>
  );
}

/** A list that did not load: an empty list would be a lie, so the screen says so and offers another try. */
export function ListLoadFailed({ title, onRetry }: { title: string; onRetry: () => unknown }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-xl border bg-card px-6 py-16 text-center">
      <CloudAlert className="size-8 text-muted-foreground" aria-hidden="true" />
      <div>
        <p className="font-medium">{title}</p>
        <p className="text-muted-foreground text-sm">Проверьте соединение и повторите.</p>
      </div>
      <Button type="button" variant="outline" onClick={() => void onRetry()}>
        <RefreshCw />
        Повторить
      </Button>
    </div>
  );
}
