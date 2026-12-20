import type { ReactNode, Ref } from "react";

/** A row of the notification settings, matching SettingsRow without importing another slice. */
export function NotificationRow({
  title,
  description,
  htmlFor,
  children,
}: {
  title: string;
  description?: ReactNode;
  htmlFor?: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between sm:gap-8">
      <div className="flex min-w-0 flex-col gap-1">
        {htmlFor ? (
          <label htmlFor={htmlFor} className="font-medium text-sm">
            {title}
          </label>
        ) : (
          <span className="font-medium text-sm">{title}</span>
        )}
        {description ? <p className="whitespace-pre-line text-muted-foreground text-sm">{description}</p> : null}
      </div>
      {children ? <div className="flex shrink-0 flex-wrap items-center gap-2">{children}</div> : null}
    </div>
  );
}

/** A titled group inside the notifications section. */
export function NotificationGroup({
  title,
  description,
  children,
  ref,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  ref?: Ref<HTMLElement>;
}) {
  return (
    <section ref={ref} className="flex flex-col">
      <h3 className="font-medium text-muted-foreground text-xs uppercase tracking-wide">{title}</h3>
      {description ? <p className="mt-1 text-muted-foreground text-sm">{description}</p> : null}
      <div className="divide-y">{children}</div>
    </section>
  );
}
