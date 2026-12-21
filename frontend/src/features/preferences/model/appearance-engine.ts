import { appearanceApi } from "../api/appearance-api";
import { appearanceStore } from "./appearance-store";
import { createAppearanceSync } from "./appearance-sync";

/**
 * Синхронизация с сервером для этой вкладки. Отдельный чанк: начальный JS только рисует внешний вид из кеша,
 * а этот модуль `startAppearance()` начинает грузить сразу, параллельно с обновлением сессии, — к моменту,
 * когда охрана панели читает настройки, он уже есть.
 */
export const appearanceSync = createAppearanceSync(appearanceStore, appearanceApi);
