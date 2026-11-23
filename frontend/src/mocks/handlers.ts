import { handlers as adminApps } from "@/features/admin-apps/mocks/handlers";
import { handlers as adminBilling } from "@/features/admin-billing/mocks/handlers";
import { handlers as adminErrors } from "@/features/admin-errors/mocks/handlers";
import { handlers as adminPlans } from "@/features/admin-plans/mocks/handlers";
import { handlers as chats } from "@/features/chats/mocks/handlers";
import { handlers as settings } from "@/features/settings/mocks/handlers";
import { handlers as upgrade } from "@/features/upgrade/mocks/handlers";
import { handlers as workspace } from "@/features/workspace/mocks/handlers";

import type { MockRoute } from "./routing";

/** Примерные маршруты всех слайсов. Слайс убирает свою строку вместе с обработчиками, когда появляется его API. */
export const mockRoutes: readonly MockRoute[] = [
  ...adminApps,
  ...adminBilling,
  ...adminErrors,
  ...adminPlans,
  ...chats,
  ...settings,
  ...upgrade,
  ...workspace,
];
