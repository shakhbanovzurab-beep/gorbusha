import { CalendarDays, Home, KanbanSquare, LifeBuoy, type LucideIcon, NotebookPen } from "lucide-react";
import { useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { GorbushaMark } from "@/components/gorbusha-mark";
import { GorbushaName } from "@/components/gorbusha-name";
import { Button } from "@/components/ui/button";
import { APP_CONFIG } from "@/config/app-config";
import { roleAreaOf } from "@/features/identity/domain/portal-role";
import { Link, usePathname } from "@/lib/navigation";

import { GoBackButton } from "./go-back-button";
import { notFoundHome } from "./not-found-targets";

type Shortcut = { href: string; label: string; icon: LucideIcon };

/** The page for an address the cabinet doesn't have, or a thing that no longer exists. */
export function NotFoundPage() {
  const t = useTranslations("pages");
  const nav = useTranslations("shell");
  const pathname = usePathname();
  const home = notFoundHome(pathname);
  const area = roleAreaOf(pathname);

  const shortcuts: Shortcut[] = [];
  if (area === "store") {
    shortcuts.push(
      { href: "/store/meetings?view=notes", label: nav("nav.notes"), icon: NotebookPen },
      { href: "/store/calendar", label: nav("nav.calendar"), icon: CalendarDays },
      { href: "/store/kanban", label: nav("nav.kanban"), icon: KanbanSquare },
      { href: "/store/support", label: nav("userMenu.support"), icon: LifeBuoy },
    );
  } else if (area === "supplier") {
    shortcuts.push(
      { href: "/app/meetings?view=notes", label: nav("nav.notes"), icon: NotebookPen },
      { href: "/app/calendar", label: nav("nav.calendar"), icon: CalendarDays },
      { href: "/app/kanban", label: nav("nav.kanban"), icon: KanbanSquare },
      { href: "/app/support", label: nav("userMenu.support"), icon: LifeBuoy },
    );
  }

  return (
    <main className="relative isolate flex min-h-dvh flex-col overflow-hidden bg-background p-safe">
      <PageMeta title={t("notFound.metaTitle")} description={t("notFound.description")} />
      <meta name="robots" content="noindex, nofollow" />

      <div
        aria-hidden="true"
        className="mask-[radial-gradient(ellipse_at_center,black_20%,transparent_72%)] absolute inset-0 -z-10 bg-[linear-gradient(to_right,var(--border)_1px,transparent_1px),linear-gradient(to_bottom,var(--border)_1px,transparent_1px)] bg-size-[56px_56px] opacity-50"
      />
      <div
        aria-hidden="true"
        className="absolute top-1/3 left-1/2 -z-10 size-[32rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary/10 blur-3xl"
      />
      <GorbushaMark
        aria-hidden="true"
        className="pointer-events-none absolute -end-28 top-1/2 -z-10 size-[32rem] -translate-y-1/2 text-foreground/5"
      />

      <header className="flex items-center px-4 py-4 sm:px-8">
        <Link
          href={home}
          prefetch={false}
          className="flex items-center gap-2.5 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <GorbushaMark className="size-6" />
          <GorbushaName capHeight={16} />
        </Link>
      </header>

      <section className="mx-auto flex w-full max-w-xl flex-1 flex-col items-center justify-center px-4 pb-20 text-center">
        <span className="rounded-full border border-border bg-background/80 px-3 py-1 font-medium text-muted-foreground text-xs backdrop-blur">
          {t("notFound.badge", { code: "404" })}
        </span>
        <p
          aria-hidden="true"
          className="mt-6 select-none bg-linear-to-b from-foreground to-foreground/10 bg-clip-text font-semibold text-[7rem] text-transparent leading-none tracking-tighter sm:text-[10rem]"
        >
          404
        </p>
        <h1 className="mt-4 text-balance font-semibold text-2xl tracking-tight sm:text-3xl">{t("notFound.title")}</h1>
        <p className="mt-3 max-w-md text-balance text-muted-foreground">{t("notFound.description")}</p>

        <div className="mt-8 flex flex-col gap-3 sm:flex-row">
          <Button asChild size="lg" className="h-11 rounded-full px-5">
            <Link href={home} prefetch={false}>
              <Home data-icon="inline-start" />
              {t("actions.goHome")}
            </Link>
          </Button>
          <GoBackButton fallbackHref={home} />
        </div>

        {shortcuts.length === 0 ? null : (
          <nav aria-label={t("notFound.popularPages")} className="mt-12 w-full">
            <p className="text-muted-foreground text-xs uppercase tracking-[0.18em]">{t("notFound.jumpTo")}</p>
            <ul className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {shortcuts.map(({ href, label, icon: Icon }) => (
                <li key={href}>
                  <Link
                    href={href}
                    prefetch={false}
                    className="flex items-center justify-center gap-2 rounded-xl border border-border bg-card/60 px-3 py-2.5 text-sm backdrop-blur transition-colors hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <Icon className="size-4 text-muted-foreground" aria-hidden="true" />
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </section>

      <footer className="relative border-border border-t px-4 py-4 text-[10px] text-muted-foreground uppercase tracking-[0.22em] sm:px-8">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4">
          <span>{APP_CONFIG.copyright}</span>
          <Link
            href={home}
            prefetch={false}
            className="rounded underline-offset-4 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {t("actions.goHome")}
          </Link>
        </div>
      </footer>
    </main>
  );
}
