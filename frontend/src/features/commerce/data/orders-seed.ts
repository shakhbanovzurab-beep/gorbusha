import type { DeliveryKind, Order, OrderItem, OrderStatus, PaymentStatus } from "../domain/orders";

type StoreKey =
  | "technomir"
  | "gadget"
  | "electro"
  | "mobila"
  | "smart"
  | "audio"
  | "laptop"
  | "hub"
  | "digital"
  | "computerra";

const STORES: Record<StoreKey, { name: string; city: string; contact: string; phone: string }> = {
  technomir: { name: "ТехноМир", city: "Москва", contact: "Игорь Лебедев", phone: "+7 (495) 120-45-67" },
  gadget: { name: "Гаджет Плюс", city: "Санкт-Петербург", contact: "Ольга Морозова", phone: "+7 (812) 330-21-08" },
  electro: { name: "ЭлектроДом", city: "Казань", contact: "Ринат Сафин", phone: "+7 (843) 205-77-10" },
  mobila: { name: "Мобила", city: "Новосибирск", contact: "Дарья Ковалёва", phone: "+7 (383) 210-55-32" },
  smart: { name: "Смарт Сити", city: "Екатеринбург", contact: "Артём Кузнецов", phone: "+7 (343) 380-12-90" },
  audio: { name: "АудиоЛаб", city: "Москва", contact: "Полина Соколова", phone: "+7 (495) 660-18-24" },
  laptop: { name: "Ноутбук 24", city: "Нижний Новгород", contact: "Сергей Волков", phone: "+7 (831) 420-66-15" },
  hub: { name: "Смартфон Хаб", city: "Тюмень", contact: "Кирилл Макаров", phone: "+7 (345) 240-88-26" },
  digital: { name: "Цифровой склад", city: "Краснодар", contact: "Екатерина Романова", phone: "+7 (861) 290-44-71" },
  computerra: { name: "Компьютерра", city: "Волгоград", contact: "Светлана Егорова", phone: "+7 (844) 260-35-51" },
};

const now = Date.now();
export const minutesAgo = (minutes: number) => now - minutes * 60_000;

export const item = (name: string, sku: string, quantity: number, price: number): OrderItem => ({
  id: sku,
  name,
  sku,
  quantity,
  price,
});

export const order = (
  number: string,
  store: StoreKey,
  createdAt: number,
  status: OrderStatus,
  payment: PaymentStatus,
  delivery: DeliveryKind,
  items: OrderItem[],
  comment?: string,
): Order => {
  const profile = STORES[store];
  return {
    id: number,
    number,
    storeName: profile.name,
    city: profile.city,
    contact: profile.contact,
    phone: profile.phone,
    createdAt,
    status,
    source: "cabinet",
    payment,
    delivery,
    items,
    comment,
  };
};
