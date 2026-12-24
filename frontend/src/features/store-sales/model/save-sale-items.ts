import { toast } from "sonner";

import { apiErrorDescription } from "@/lib/api/error-description";
import { ApiError } from "@/lib/api/errors";

import type { StoreSale } from "../domain/sale";
import type { SaleLineDraft } from "../domain/sale-lines";
import { changeSaleItems } from "./sales";

/** Отказы, после которых на экране уже не та продажа: её нужно показать заново. */
const OUTDATED: Record<string, string> = {
  sale_changed: "Состав уже изменился. Проверьте новый и повторите правку.",
  sale_not_editable: "Продажа больше не ожидает оплаты.",
};
const UNKNOWN_PRODUCT = "У товара больше нет цены продажи. Проверьте его в «Моих товарах».";

/** Сохраняет состав; если продажу успели изменить, показывает её новой и правку не теряет молча. */
export async function saveSaleItems(
  sale: StoreSale,
  lines: SaleLineDraft[],
  screen: { reload: () => Promise<StoreSale[]>; show: (sale: StoreSale) => void },
): Promise<boolean> {
  try {
    screen.show(await changeSaleItems(sale.id, lines));
    toast.success("Состав изменён");
    void screen.reload();
    return true;
  } catch (error) {
    const code = error instanceof ApiError ? (error.code ?? "") : "";
    const outdated = OUTDATED[code];
    const reason = code === "sale_product_unknown" ? UNKNOWN_PRODUCT : outdated;
    toast.error("Не удалось изменить состав", { description: reason ?? apiErrorDescription(error) });
    if (outdated) {
      const fresh = (await screen.reload()).find((item) => item.id === sale.id);
      if (fresh) screen.show(fresh);
    }
    return false;
  }
}
