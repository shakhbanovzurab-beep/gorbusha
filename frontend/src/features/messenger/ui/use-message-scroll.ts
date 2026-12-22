import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";

import type { Chat } from "../domain/types";
import { useMessengerStore } from "../model/store";

const NEAR_BOTTOM = 80;
const NEAR_TOP = 600;

interface Anchor {
  row: HTMLElement;
  top: number;
}

const rowsOf = (container: HTMLElement) => container.querySelectorAll<HTMLElement>("[data-message-id]");

/** Первая строка на экране: по ней лента держит место, когда выше что-то появилось или подросло. */
function anchorOf(container: HTMLElement): Anchor | null {
  const rows = rowsOf(container);
  const edge = container.getBoundingClientRect().top;
  let low = 0;
  let high = rows.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (rows[middle].getBoundingClientRect().bottom > edge) high = middle;
    else low = middle + 1;
  }
  const row = rows[low];
  return row ? { row, top: row.getBoundingClientRect().top - edge } : null;
}

interface Position {
  bottom: boolean;
  /** Прокрутка в прошлый раз: по ней видно, что человек ушёл вверх сам. */
  top: number;
  anchor: Anchor | null;
  opened: boolean;
}

const toBottom = (container: HTMLElement, position: Position) => {
  position.bottom = true;
  container.scrollTop = container.scrollHeight;
};

/** Первый показ: на границе непрочитанного, а без неё — внизу. */
function openAt(container: HTMLElement, position: Position): void {
  position.opened = true;
  const divider = container.querySelector<HTMLElement>("[data-unread-divider]");
  if (!divider) {
    toBottom(container, position);
    return;
  }
  container.scrollTop += divider.getBoundingClientRect().top - container.getBoundingClientRect().top - 48;
  position.bottom = container.scrollHeight - container.scrollTop - container.clientHeight < NEAR_BOTTOM;
  position.anchor = anchorOf(container);
}

/** Высота изменилась: внизу — остаться внизу, иначе — вернуть прочитанную строку на её место. */
function hold(container: HTMLElement, position: Position): void {
  if (position.bottom) {
    container.scrollTop = container.scrollHeight;
    return;
  }
  const { anchor } = position;
  if (!anchor?.row.isConnected) return;
  const moved = anchor.row.getBoundingClientRect().top - container.getBoundingClientRect().top - anchor.top;
  if (Math.abs(moved) > 0.5) container.scrollTop += moved;
}

/**
 * Прокрутка ленты: открывается на первом непрочитанном, держится низа, не прыгает от подгруженной истории,
 * картинок и клавиатуры, подгружает старое заранее и отмечает прочитанным только то, что дошло до экрана.
 */
export function useMessageScroll(chat: Chat, container: RefObject<HTMLDivElement | null>) {
  const loadOlder = useMessengerStore((state) => state.loadOlder);
  const seen = useMessengerStore((state) => state.seen);
  const position = useRef<Position>({ bottom: true, top: 0, anchor: null, opened: false });
  const [away, setAway] = useState(false);
  const { id, loaded, hasOlder } = chat;
  const last = chat.messages.at(-1);
  const lastKey = last?.clientId ?? last?.id;
  const sending = last?.from === "me" && last.seq === undefined;

  useLayoutEffect(() => {
    const element = container.current;
    if (element && loaded && !position.current.opened) openAt(element, position.current);
  }, [loaded, container]);

  // Своё новое сообщение всегда показывается, где бы человек ни читал.
  useLayoutEffect(() => {
    if (sending && lastKey && container.current) toBottom(container.current, position.current);
  }, [sending, lastKey, container]);

  useEffect(() => {
    const element = container.current;
    const content = element?.firstElementChild;
    if (!element || !content) return;
    const observer = new ResizeObserver(() => {
      hold(element, position.current);
      // Короткая страница не заполнила экран: прокручивать нечего, а история выше есть.
      if (hasOlder && element.scrollTop < NEAR_TOP) void loadOlder(id).catch(() => undefined);
    });
    observer.observe(content);
    observer.observe(element);
    return () => observer.disconnect();
  }, [container, hasOlder, id, loadOlder]);

  // «Прочитано» значит, что низ ленты действительно был на экране видимой вкладки.
  useEffect(() => {
    const look = () => {
      if (position.current.bottom) seen();
    };
    if (loaded && lastKey) look();
    document.addEventListener("visibilitychange", look);
    return () => document.removeEventListener("visibilitychange", look);
  }, [loaded, lastKey, seen]);

  const onScroll = () => {
    const element = container.current;
    if (!element) return;
    const near = element.scrollHeight - element.scrollTop - element.clientHeight < NEAR_BOTTOM;
    // Фото подросло раньше, чем лента успела опуститься: до низа далеко, но вверх никто не листал.
    const bottom = near || (position.current.bottom && element.scrollTop >= position.current.top - 1);
    position.current.bottom = bottom;
    position.current.top = element.scrollTop;
    position.current.anchor = bottom ? null : anchorOf(element);
    setAway(!bottom);
    if (bottom) seen();
    if (hasOlder && element.scrollTop < NEAR_TOP) void loadOlder(id).catch(() => undefined);
  };

  const scrollTo = (messageId: string): boolean => {
    const row = container.current?.querySelector<HTMLElement>(`[data-message-id="${CSS.escape(messageId)}"]`);
    if (!row) return false;
    position.current.bottom = false;
    row.scrollIntoView({ block: "center" });
    return true;
  };

  const scrollDown = () => {
    if (container.current) toBottom(container.current, position.current);
  };

  return { away, onScroll, scrollTo, scrollDown };
}
