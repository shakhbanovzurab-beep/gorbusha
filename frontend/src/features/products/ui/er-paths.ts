import type { SchemaRelation } from "../domain/schema";

export type Box = { x: number; y: number; width: number; height: number };

export type RelationPath = {
  key: string;
  d: string;
  label: string;
  labelX: number;
  labelY: number;
  anchor: "start" | "middle" | "end";
  dashed: boolean;
};

const kindWord = (kind: SchemaRelation["kind"]) =>
  kind === "one-to-many" ? "1:N" : kind === "one-to-one" ? "1:1" : "M:N";

/** Orthogonal paths between the measured cards; lines run behind the cards. */
export function layoutRelations(boxes: ReadonlyMap<string, Box>, relations: readonly SchemaRelation[]): RelationPath[] {
  const paths: RelationPath[] = [];
  for (const relation of relations) {
    const from = boxes.get(relation.from);
    const to = boxes.get(relation.to);
    if (!from || !to) continue;
    const startY = from.y + from.height / 2;
    const endY = to.y + to.height / 2;
    const key = `${relation.from}:${relation.to}`;
    const label = `${kindWord(relation.kind)} · ${relation.label}`;
    const dashed = relation.dashed === true;

    if (to.x > from.x + from.width) {
      const startX = from.x + from.width;
      const endX = to.x;
      const mid = startX + (endX - startX) / 2;
      paths.push({
        key,
        d: `M ${startX} ${startY} H ${mid} V ${endY} H ${endX}`,
        label,
        labelX: mid,
        labelY: (startY + endY) / 2 - 7,
        anchor: "middle",
        dashed,
      });
      continue;
    }
    if (to.x + to.width <= from.x) {
      const startX = from.x;
      const endX = to.x + to.width;
      const mid = (startX + endX) / 2;
      paths.push({
        key,
        d: `M ${startX} ${startY} H ${mid} V ${endY} H ${endX}`,
        label,
        labelX: mid,
        labelY: (startY + endY) / 2 - 7,
        anchor: "middle",
        dashed,
      });
      continue;
    }
    // Соседние карточки одной колонки соединяются вертикально: короткая прямая без петли.
    if (to.y >= from.y + from.height || from.y >= to.y + to.height) {
      const x = from.x + from.width / 2;
      const down = to.y >= from.y;
      const start = down ? from.y + from.height : from.y;
      const end = down ? to.y : to.y + to.height;
      paths.push({
        key,
        d: `M ${x} ${start} V ${end}`,
        label,
        labelX: x - 8,
        labelY: (start + end) / 2,
        anchor: "end",
        dashed,
      });
      continue;
    }
    // Перекрытые по вертикали карточки — редкий случай; петля уходит в ближний зазор.
    const onLeft = from.x > 300;
    const x = onLeft ? from.x - 24 : Math.max(from.x + from.width, to.x + to.width) + 24;
    const d = onLeft
      ? `M ${from.x} ${startY} H ${x} V ${endY} H ${to.x}`
      : `M ${from.x + from.width} ${startY} H ${x} V ${endY} H ${to.x + to.width}`;
    paths.push({
      key,
      d,
      label,
      labelX: onLeft ? x - 6 : x + 6,
      labelY: (startY + endY) / 2,
      anchor: onLeft ? "end" : "start",
      dashed,
    });
  }
  return paths;
}
