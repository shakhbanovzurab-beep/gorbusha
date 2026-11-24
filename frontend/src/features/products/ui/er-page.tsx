import { ChevronLeft, Network } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Link } from "@/lib/navigation";

import { ErCanvas } from "./er-canvas";

/** The standalone page opened in a new tab from the SQL toolbar. */
export function ErDiagramPage() {
  return (
    <div className="flex h-dvh min-h-0 flex-col bg-background">
      <header className="flex shrink-0 items-start gap-3 border-b px-5 py-3">
        <Button variant="ghost" size="icon-sm" asChild aria-label="Вернуться к товарам">
          <Link href="/app/products">
            <ChevronLeft />
          </Link>
        </Button>
        <Network className="mt-0.5 size-5 text-muted-foreground" aria-hidden="true" />
        <div className="min-w-0">
          <h1 className="font-semibold text-lg">ER-диаграмма каталога</h1>
          <p className="text-muted-foreground text-xs">
            Таблицы, ключи и связи. Пунктиром — SQL-представление products; за ним стоят настоящие таблицы.
          </p>
        </div>
      </header>

      <div className="min-h-0 flex-1 overflow-auto bg-muted/20">
        <ErCanvas />
      </div>

      <footer className="flex shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-t bg-card px-5 py-2 text-muted-foreground text-xs">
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
