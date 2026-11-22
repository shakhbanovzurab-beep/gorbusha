import { createContext, type ReactNode, useContext } from "react";

import type { Panel } from "./panel";

/** Панель, внутри которой отрисован экран: личный кабинет, магазин или админка. */
const PanelContext = createContext<Panel>("dashboard");

export function PanelProvider({ panel, children }: { panel: Panel; children: ReactNode }) {
  return <PanelContext.Provider value={panel}>{children}</PanelContext.Provider>;
}

/** Текущая панель для общих компонентов (настройки, поиск), которым она нужна без пропа. */
export function usePanel(): Panel {
  return useContext(PanelContext);
}
