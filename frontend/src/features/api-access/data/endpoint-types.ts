import type { ApiAccount, ApiScope } from "../domain/contract";

export interface ApiEndpointDoc {
  id: string;
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  path: string;
  scope: ApiScope;
  group: "Каталог" | "Заказы" | "Партнёры";
  title: string;
  description: string;
  accounts: ApiAccount[];
  /** Пробный запрос доступен для безопасных методов: он ничего не меняет на платформе. */
  sampleResponse: unknown;
  requestBody?: unknown;
}

export const both: ApiAccount[] = ["supplier", "store"];
