import { whiteboardsApi } from "../api/whiteboards-api";
import type { TemplateId } from "../domain/templates";
import { templateScene } from "../domain/templates";

export const duplicateBoard = whiteboardsApi.duplicate;
export const removeBoard = whiteboardsApi.remove;

export async function createBoard(title: string, template: TemplateId = "blank") {
  const board = await whiteboardsApi.create(title);
  const scene = await templateScene(template);
  if (scene) {
    await whiteboardsApi.save(board.id, {
      elements: scene.elements,
      files: scene.files,
      version: 0,
    });
  }
  return board;
}
