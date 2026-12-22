/** Место окошка внутри области: доли свободного хода, 0 — левый или верхний край, 1 — правый или нижний. */
export interface WindowPlace {
  x: number;
  y: number;
}

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

const share = (offset: number, room: number) => (room <= 0 ? 0 : Math.min(1, Math.max(0, offset / room)));

/**
 * Где окошко окажется, если сдвинуть его на `dx` и `dy` пикселей: край области не пускает дальше. Доли, а не
 * пиксели, держат место и после поворота телефона или нового размера окна.
 */
export function movedPlace(area: Box, item: Box, dx: number, dy: number): WindowPlace {
  return {
    x: share(item.left - area.left + dx, area.width - item.width),
    y: share(item.top - area.top + dy, area.height - item.height),
  };
}
