export interface ShopBotSettings {
  enabled: boolean;
  title: string;
  description: string;
  managerUsername: string | null;
  contactPhone: string;
  paymentTerms: string;
  deliveryTerms: string;
}

export interface ShopBotSettingsDraft {
  enabled?: boolean;
  title?: string;
  description?: string;
  manager_username?: string | null;
  contact_phone?: string;
  payment_terms?: string;
  delivery_terms?: string;
}
