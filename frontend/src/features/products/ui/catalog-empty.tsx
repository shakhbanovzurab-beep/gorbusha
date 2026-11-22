import { SearchX } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";

/** The catalogue before the first import. */
export function CatalogEmpty({ onUpload }: { onUpload: () => void }) {
  return (
    <Empty className="border bg-card py-14">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <SearchX />
        </EmptyMedia>
        <EmptyTitle>В каталоге пока нет товаров</EmptyTitle>
        <EmptyDescription>Загрузите прайс поставщика — товары появятся здесь автоматически.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button type="button" size="sm" onClick={onUpload}>
          Импортировать прайс
        </Button>
      </EmptyContent>
    </Empty>
  );
}

/** The catalogue with filters that match nothing. */
export function CatalogNoMatches({ onReset }: { onReset: () => void }) {
  return (
    <Empty className="border bg-card py-14">
      <EmptyHeader>
        <EmptyMedia variant="icon">
          <SearchX />
        </EmptyMedia>
        <EmptyTitle>Ничего не найдено</EmptyTitle>
        <EmptyDescription>Измените фильтры или сбросьте их.</EmptyDescription>
      </EmptyHeader>
      <EmptyContent>
        <Button type="button" variant="outline" size="sm" onClick={onReset}>
          Сбросить фильтры
        </Button>
      </EmptyContent>
    </Empty>
  );
}
