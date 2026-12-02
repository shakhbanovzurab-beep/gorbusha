export type ShopBotStatus = "new" | "confirmed" | "packed" | "shipped" | "done" | "cancelled";

export interface ShopBotSettings {
  enabled: boolean;
  title: string;
  description: string;
  managerChatId: string | null;
  contactPhone: string;
  paymentTerms: string;
  deliveryTerms: string;
}

export interface ShopBotSettingsDraft {
  enabled?: boolean;
  title?: string;
  description?: string;
  manager_chat_id?: string | null;
  contact_phone?: string;
  payment_terms?: string;
  delivery_terms?: string;
}

export interface ShopBotOrderLine {
  sku: string;
  name: string;
  price: number;
  quantity: number;
  total: number;
}

export interface ShopBotOrder {
  id: string;
  number: string;
  status: ShopBotStatus;
  customerName: string;
  phone: string;
  telegramUserId: number;
  address: string;
  comment: string;
  total: number;
  currency: string;
  createdAt: number;
  items: ShopBotOrderLine[];
}

export interface ShopBotOrderPage {
  items: ShopBotOrder[];
  nextCursor: string | null;
}

export const STATUS_LABELS: Record<ShopBotStatus, string> = {
  new: "Новая",
  confirmed: "Подтверждена",
  packed: "Собрана",
  shipped: "Отправлена",
  done: "Завершена",
  cancelled: "Отменена",
};

export const NEXT_STATUS: Record<ShopBotStatus, ShopBotStatus | null> = {
  new: "confirmed",
  confirmed: "packed",
  packed: "shipped",
  shipped: "done",
  done: null,
  cancelled: null,
};

export const NEXT_ACTION: Record<ShopBotStatus, string> = {
  new: "Подтвердить",
  confirmed: "Собрана",
  packed: "Отправлена",
  shipped: "Завершить",
  done: "",
  cancelled: "",
};
