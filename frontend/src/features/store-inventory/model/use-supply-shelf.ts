"use client";

import { useInfiniteQuery } from "@tanstack/react-query";

import { liveDomains } from "@/lib/api/query-domains";

import { type SupplyShelfListOut, type SupplyShelfMoveIn, supplyApi } from "../api/supply-api";
import type { ShelfLeftover, ShelfModel, ShelfTotals } from "../domain/supply-shelf";
import { SUPPLY_KEY, useSupplyWrite } from "./use-supply";

interface ShelfPage {
  items: ShelfModel[];
  nextCursor: string | null;
  totals: ShelfTotals;
  leftovers: ShelfLeftover[];
}

const pageOf = (page: SupplyShelfListOut): ShelfPage => ({
  items: page.items.map((item) => ({
    subject: item.subject,
    name: item.name,
    goods: item.skus.length,
    categories: item.categories,
    origin: item.origin,
    doubt: item.doubt,
    line: item.line,
    lineGoods: item.line_goods,
    rule: item.rule,
    unplaced: item.unplaced,
  })),
  nextCursor: page.next_cursor,
  totals: { models: page.total, placed: page.placed_goods, unplaced: page.unplaced_goods },
  leftovers: page.leftovers,
});

/** Модели трансляции с их категориями, постранично; неразложенные идут первыми. */
export function useSupplyShelf(filters: { query: string; unplaced: boolean }) {
  return useInfiniteQuery({
    queryKey: [SUPPLY_KEY, "shelf", filters.query, filters.unplaced],
    queryFn: async ({ pageParam }) =>
      pageOf(
        await supplyApi.shelf({
          q: filters.query,
          unplaced: filters.unplaced,
          ...(pageParam ? { cursor: pageParam } : {}),
        }),
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    meta: liveDomains("inventory"),
  });
}

/** Поправить категорию модели или всех похожих товаров, включая будущие. */
export const useShelfMove = () =>
  useSupplyWrite(
    (move: Pick<SupplyShelfMoveIn, "subjects" | "category_id"> & { automatic?: boolean }) =>
      supplyApi.file({ automatic: false, ...move }),
    "Не удалось изменить категорию",
  );
