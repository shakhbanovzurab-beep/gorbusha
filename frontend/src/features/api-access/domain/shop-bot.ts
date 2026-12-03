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
