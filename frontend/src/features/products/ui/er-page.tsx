import { ChevronLeft, Network } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Link } from "@/lib/navigation";

import { ErCanvas } from "./er-canvas";
import { ErMobileView } from "./er-mobile";

/** The standalone page opened in a new tab from the SQL toolbar. */
export function ErDiagramPage() {
  return (
    <div className="flex h-dvh min-h-0 flex-col bg-background p-safe">
      <header className="flex shrink-0 items-start gap-2 border-b px-4 py-3 sm:gap-3 sm:px-5">
        <Button variant="ghost" size="icon-sm" asChild aria-label="Вернуться к товарам">
          <Link href="/app/products">
            <ChevronLeft className="rtl:-scale-x-100" />
          </Link>
        </Button>
        <Network className="mt-0.5 size-5 shrink-0 text-muted-foreground" aria-hidden="true" />
        <div className="min-w-0">
          <h1 className="font-semibold text-base sm:text-lg">ER-диаграмма каталога</h1>
          <p className="text-muted-foreground text-xs">
            Таблицы, ключи и связи. Пунктиром — SQL-представление products; за ним стоят настоящие таблицы.
          </p>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto bg-muted/20 xl:hidden">
        <ErMobileView />
      </div>
      <div className="hidden min-h-0 flex-1 overflow-auto bg-muted/20 xl:block">
        <ErCanvas />
      </div>

      <footer className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-t bg-card px-4 py-2 text-muted-foreground text-xs sm:px-5">
        <span>
          <b className="font-semibold text-foreground">PK</b> первичный ключ
        </span>
        <span>
          <b className="font-semibold text-foreground">FK</b> внешний ключ
        </span>
        <span>
          <b className="font-semibold text-foreground">UK</b> уникальный ключ
        </span>
        <span className="ms-auto">Линии: 1:N, 1:1, M:N; подпись называет связь</span>
      </footer>
    </div>
  );
}
