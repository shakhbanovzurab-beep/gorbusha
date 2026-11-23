import type { Scene } from "./contract";

export type TemplateId = "blank" | "flow" | "retro";

const container = (id: string, x: number, y: number, width: number, height: number, text: string) => ({
  type: "rectangle" as const,
  id,
  x,
  y,
  width,
  height,
  backgroundColor: "#e0f2fe",
  strokeColor: "#0369a1",
  label: { text, fontSize: 20 },
});

const arrow = (id: string, start: string, end: string, x: number, y: number) => ({
  type: "arrow" as const,
  id,
  x,
  y,
  start: { id: start },
  end: { id: end },
});

/** The starting scenes a new board may take; converted by the editor on demand. */
export async function templateScene(template: TemplateId): Promise<Scene | null> {
  if (template === "blank") return null;
  const { convertToExcalidrawElements } = await import("@excalidraw/excalidraw");
  const skeleton =
    template === "flow"
      ? [
          container("start", 0, 0, 180, 80, "Начало"),
          container("middle", 260, 0, 180, 80, "Процесс"),
          container("end", 520, 0, 180, 80, "Готово"),
          arrow("a1", "start", "middle", 180, 40),
          arrow("a2", "middle", "end", 440, 40),
        ]
      : [
          container("good", 0, 0, 220, 360, "Что получилось"),
          container("bad", 250, 0, 220, 360, "Что мешало"),
          container("actions", 500, 0, 220, 360, "Что сделать"),
        ];
  const elements = convertToExcalidrawElements(skeleton as Parameters<typeof convertToExcalidrawElements>[0], {
    regenerateIds: false,
  });
  return {
    elements: elements as unknown as Record<string, unknown>[],
    files: {},
    version: 0,
    updated_at: null,
  };
}
