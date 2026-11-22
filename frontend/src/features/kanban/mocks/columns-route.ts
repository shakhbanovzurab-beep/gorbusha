import { JsonResponse } from "@/mocks/runtime";

import type { ColumnHead } from "../domain/boards-contract";
import { findBoard, touch } from "./demo-board";

const missing = () => Response.json({ detail: "board_not_found" }, { status: 404 });

/** `/v1/boards/{id}/columns`: add a column at a position. */
export const columnsRoute = {
  async POST(request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    if (!board) return missing();
    const body = (await request.json()) as {
      title: string;
      kind: ColumnHead["kind"];
      position: number;
      color?: ColumnHead["color"];
    };
    const head: ColumnHead = {
      id: crypto.randomUUID(),
      title: body.title,
      kind: body.kind,
      color: body.color ?? null,
      collapsed: false,
    };
    board.columns.splice(body.position, 0, { head, cardIds: [] });
    touch(board);
    return JsonResponse.json(head, { status: 201 });
  },
};

/** `/v1/boards/{id}/columns/{column_id}`: rename, recolour, collapse or move one column. */
export const columnRoute = {
  async PATCH(request: Request, { params }: { params: Promise<{ board_id: string; column_id: string }> }) {
    const { board_id, column_id } = await params;
    const board = findBoard(board_id);
    const column = board?.columns.find((item) => item.head.id === column_id);
    if (!board || !column) return missing();
    const body = (await request.json()) as {
      title?: string | null;
      color?: ColumnHead["color"];
      collapsed?: boolean | null;
      position?: number | null;
    };
    if (body.title) column.head.title = body.title;
    if ("color" in body) column.head.color = body.color ?? null;
    if (body.collapsed !== undefined && body.collapsed !== null) column.head.collapsed = body.collapsed;
    if (body.position !== undefined && body.position !== null) {
      board.columns = board.columns.filter((item) => item !== column);
      board.columns.splice(body.position, 0, column);
    }
    touch(board);
    return JsonResponse.json(column.head);
  },
  async DELETE(_request: Request, { params }: { params: Promise<{ board_id: string; column_id: string }> }) {
    const { board_id, column_id } = await params;
    const board = findBoard(board_id);
    const column = board?.columns.find((item) => item.head.id === column_id);
    if (!board || !column) return missing();
    const target = board.columns.find((item) => item !== column && item.head.kind === column.head.kind);
    if (target) target.cardIds.push(...column.cardIds);
    board.columns = board.columns.filter((item) => item !== column);
    touch(board);
    return new Response(null, { status: 204 });
  },
};
