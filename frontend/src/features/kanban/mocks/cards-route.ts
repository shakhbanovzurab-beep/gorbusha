import { JsonResponse } from "@/mocks/runtime";

import type { Priority } from "../domain/tasks-contract";
import { findBoard, moveCard, touch } from "./demo-board";
import { blankCard } from "./demo-builders";

const missing = () => Response.json({ detail: "board_not_found" }, { status: 404 });

/** `/v1/boards/{id}/cards`: a new card in a column. */
export const cardsRoute = {
  async POST(request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    const body = (await request.json()) as { title: string; column_id: string; position: number };
    const target = board?.columns.find((column) => column.head.id === body.column_id);
    if (!board || !target) return missing();
    const item = blankCard(crypto.randomUUID(), body.title, target.head.kind);
    board.cards[item.id] = item;
    target.cardIds.splice(body.position, 0, item.id);
    touch(board);
    return JsonResponse.json(item, { status: 201 });
  },
};

/** `/v1/boards/{id}/cards/{task_id}`: title, priority or a move. */
export const cardRoute = {
  async PATCH(request: Request, { params }: { params: Promise<{ board_id: string; task_id: string }> }) {
    const { board_id, task_id } = await params;
    const board = findBoard(board_id);
    const item = board?.cards[task_id];
    if (!board || !item) return missing();
    const body = (await request.json()) as {
      title?: string | null;
      priority?: Priority | null;
      column_id?: string | null;
      position?: number | null;
    };
    if (body.title) item.title = body.title;
    if ("priority" in body) item.priority = body.priority ?? null;
    if (body.column_id && body.position !== undefined && body.position !== null) {
      moveCard(board, task_id, body.column_id, body.position);
    } else {
      touch(board);
    }
    return JsonResponse.json(item);
  },
};
