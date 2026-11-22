import { JsonResponse } from "@/mocks/runtime";

import type { Comment, TaskDetail, TaskPatch } from "../domain/tasks-contract";
import { demo, findTask, touch } from "./demo-board";
import type { DemoBoard } from "./demo-types";
import { taskDetail } from "./demo-views";

const missing = () => Response.json({ detail: "task_not_found" }, { status: 404 });

/** `/v1/tasks/today`: the day's tasks; the demo board does not feed this view. */
export const todayRoute = {
  GET: () => JsonResponse.json({ items: [] }),
};

/** `/v1/tasks/{id}`: one card as a task, with its description and subtasks. */
export const taskRoute = {
  async GET(_request: Request, { params }: { params: Promise<{ task_id: string }> }) {
    const { task_id } = await params;
    const found = findTask(task_id);
    return found ? JsonResponse.json<TaskDetail>(taskDetail(found.board, task_id) as TaskDetail) : missing();
  },
  async PATCH(request: Request, { params }: { params: Promise<{ task_id: string }> }) {
    const { task_id } = await params;
    const found = findTask(task_id);
    if (!found) return missing();
    const body = (await request.json()) as TaskPatch;
    const { board, card } = found;
    if (body.title) card.title = body.title;
    if ("priority" in body) card.priority = body.priority ?? null;
    if ("starts_on" in body) card.starts_on = body.starts_on ?? null;
    if ("due_on" in body) card.due_on = body.due_on ?? null;
    if (typeof body.assignee_name === "string") card.assignee = { user_id: null, name: body.assignee_name };
    if (body.assignee_name === null) card.assignee = null;
    if (body.description !== undefined) demo().descriptions[task_id] = body.description ?? "";
    if (body.status && body.status !== card.status) {
      card.status = body.status;
      const target = board.columns.find((column) => column.head.kind === body.status);
      if (target) {
        for (const column of board.columns) column.cardIds = column.cardIds.filter((id) => id !== task_id);
        target.cardIds.unshift(task_id);
      }
    }
    touch(board);
    return JsonResponse.json<TaskDetail>(taskDetail(board, task_id) as TaskDetail);
  },
  async DELETE(_request: Request, { params }: { params: Promise<{ task_id: string }> }) {
    const { task_id } = await params;
    const found = findTask(task_id);
    if (!found) return missing();
    removeTask(found.board, task_id);
    return new Response(null, { status: 204 });
  },
};

function removeTask(board: DemoBoard, taskId: string) {
  delete board.cards[taskId];
  for (const column of board.columns) column.cardIds = column.cardIds.filter((id) => id !== taskId);
  touch(board);
}

/** `/v1/tasks/delete`: delete several cards at once. */
export const tasksDeleteRoute = {
  async POST(request: Request) {
    const body = (await request.json()) as { task_ids: string[] };
    for (const taskId of body.task_ids) {
      const found = findTask(taskId);
      if (found) removeTask(found.board, taskId);
    }
    return new Response(null, { status: 204 });
  },
};

/** `/v1/tasks/{id}/comments`: the card's discussion. */
export const commentsRoute = {
  async GET(_request: Request, { params }: { params: Promise<{ task_id: string }> }) {
    const { task_id } = await params;
    return JsonResponse.json({ items: demo().comments[task_id] ?? [], next_cursor: null });
  },
  async POST(request: Request, { params }: { params: Promise<{ task_id: string }> }) {
    const { task_id } = await params;
    const found = findTask(task_id);
    if (!found) return missing();
    const body = (await request.json()) as { body: string };
    const comment: Comment = {
      id: crypto.randomUUID(),
      author: { user_id: "user-1", name: "Анна", is_you: true },
      body: body.body,
      created_at: new Date().toISOString(),
      edited_at: null,
    };
    demo().comments[task_id] = [...(demo().comments[task_id] ?? []), comment];
    found.card.comment_count += 1;
    touch(found.board);
    return JsonResponse.json(comment, { status: 201 });
  },
};
