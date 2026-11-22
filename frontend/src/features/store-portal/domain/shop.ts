/** The shop account the store platform works on behalf of: one connected shop in the shared ecosystem. */
export interface ShopProfile {
  id: string;
  name: string;
  legalName: string;
  city: string;
  address: string;
  contact: string;
  phone: string;
  email: string;
  plan: "Старт" | "Рост" | "Бизнес" | "Про";
  since: string;
}

/** The demo shop is the same «ТехноМир» whose orders the supplier cabinet sees. */
export const SHOP_PROFILE: ShopProfile = {
  id: "technomir",
  name: "ТехноМир",
  legalName: "ООО «ТехноМир»",
  city: "Москва",
  address: "ул. Тверская, 18",
  contact: "Игорь Лебедев",
  phone: "+7 (495) 120-45-67",
  email: "hello@technomir.ru",
  plan: "Бизнес",
  since: "2024-03-12",
};
