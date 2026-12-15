import { create } from "zustand";

import type { MailFilters, MailPlace } from "../domain/types";

type MailRoute = {
  place: MailPlace;
  filters: MailFilters;
  /** Открытое письмо (последнее письмо цепочки в списке). */
  openId: string | null;
  /** Выбранные флажками письма для массовых действий. */
  selected: ReadonlySet<string>;
};

const useRouteStore = create<MailRoute>(() => ({
  place: { kind: "view", view: "inbox" },
  filters: {},
  openId: null,
  selected: new Set(),
}));

export const useMailPlace = () => useRouteStore((state) => state.place);
export const useMailFilters = () => useRouteStore((state) => state.filters);
export const useOpenId = () => useRouteStore((state) => state.openId);
export const useSelected = () => useRouteStore((state) => state.selected);
export const useIsSelected = (id: string) => useRouteStore((state) => state.selected.has(id));

/** Переходы почты: из обработчиков, без подписки на состояние. */
export const mailRoute = {
  go: (place: MailPlace) => useRouteStore.setState({ place, openId: null, selected: new Set(), filters: {} }),
  filter: (filters: MailFilters) => useRouteStore.setState({ filters, openId: null, selected: new Set() }),
  open: (id: string | null) => useRouteStore.setState({ openId: id }),
  toggle: (id: string) =>
    useRouteStore.setState((state) => {
      const next = new Set(state.selected);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return { selected: next };
    }),
  selectAll: (ids: readonly string[]) => useRouteStore.setState({ selected: new Set(ids) }),
  clearSelection: () => useRouteStore.setState({ selected: new Set() }),
  current: () => useRouteStore.getState(),
};
