// Моки разработки слайса, по записи на путь. Использование — уже на путях бэкенда `/v1` (billing, шаг 6);
// остальное — учебные `/api/settings/*`, пока их слайсы не опубликуют API (F2-D1). Коннекторы — на API бэкенда.
import { type MockRoute, mockRoute } from "@/mocks/routing";

import { leoSettingsRoute } from "./leo-settings-route";
import { mcpServerRoute, mcpServersRoute } from "./mcp-route";
import { settingsRoute } from "./settings-route";

export const handlers: MockRoute[] = [
  mockRoute("/api/settings", settingsRoute, ["GET", "PATCH"]),
  mockRoute("/v1/agent/settings", leoSettingsRoute, ["GET", "PATCH"]),
  mockRoute("/api/settings/mcp", mcpServersRoute, ["GET", "POST"]),
  mockRoute("/api/settings/mcp/:id", mcpServerRoute, ["PATCH", "DELETE"]),
];
