import type { StoreStatus } from "./store";

/** One store of the platform as the supplier directory shows it: public fields only. */
export interface StoreDirectoryItem {
  id: string;
  name: string;
  city: string;
  phone: string;
  profile: string;
  address: string;
  contact_name: string;
  telegram_username: string;
  status: StoreStatus;
  registered_at: string | null;
  avatar_url: string | null;
}

/** A page of the platform's stores. */
export interface StoreDirectoryPage {
  items: StoreDirectoryItem[];
  next_cursor: string | null;
}
