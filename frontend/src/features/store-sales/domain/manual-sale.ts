/** One line being edited in the manual sale form. */
export interface ManualSaleLineDraft {
  id: string;
  sku: string;
  name: string;
  quantity: number;
  price: number;
  cost: number;
}

export const emptyManualSaleLine = (): ManualSaleLineDraft => ({
  id: crypto.randomUUID(),
  sku: "",
  name: "",
  quantity: 1,
  price: 0,
  cost: 0,
});
