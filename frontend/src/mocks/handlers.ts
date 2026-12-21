import { handlers as chats } from "@/features/chats/mocks/handlers";
import { notificationRoutes } from "@/features/notifications/mocks/notifications-route";
import { appearanceRoute } from "@/features/preferences/mocks/appearance-route";
import { handlers as settings } from "@/features/settings/mocks/handlers";
import { handlers as workspace } from "@/features/workspace/mocks/handlers";

import { type MockRoute, mockRoute } from "./routing";

/** Примерные маршруты всех слайсов. Слайс убирает свою строку вместе с обработчиками, когда появляется его API. */
export const mockRoutes: readonly MockRoute[] = [
  ...chats,
  ...settings,
  ...workspace,
  ...notificationRoutes,
  mockRoute("/v1/me/appearance", appearanceRoute, ["GET", "PATCH", "DELETE"]),
];
