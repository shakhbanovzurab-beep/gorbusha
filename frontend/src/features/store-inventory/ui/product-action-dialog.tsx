import type { ProductRowAction, StoreProduct } from "../domain/product";
import { MARKUP_ACTION, STOCK_ACTION } from "../domain/value-action";
import type { ProductCategory } from "../model/categories";
import { ProductMoveDialog } from "./product-move-dialog";
import { ProductValueDialog } from "./product-value-dialog";

/** Move, markup or stock action for one product row, using the same bulk rules as the selection bar. */
export function ProductActionDialog({
  action: { kind, product },
  categories,
  onClose,
  onApplied,
}: {
  action: { kind: ProductRowAction; product: StoreProduct };
  categories: ProductCategory[];
  onClose: () => void;
  onApplied: () => void;
}) {
  if (kind === "move") {
    return <ProductMoveDialog product={product} categories={categories} onClose={onClose} onApplied={onApplied} />;
  }
  return (
    <ProductValueDialog
      action={kind === "markup" ? MARKUP_ACTION : STOCK_ACTION}
      product={product}
      onClose={onClose}
      onApplied={onApplied}
    />
  );
}
