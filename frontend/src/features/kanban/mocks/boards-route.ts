import { JsonResponse } from "@/mocks/runtime";

import { BOARD_TEMPLATES, type BoardTemplate, type TemplateColumn } from "../domain/board";
import type { BoardSummary, BoardsResponse } from "../domain/boards-contract";
import { demo, findBoard, touch } from "./demo-board";
import type { DemoBoard } from "./demo-types";
import { boardDetail } from "./demo-views";

const TEMPLATE_TITLES: Record<TemplateColumn, string> = {
  backlog: "Бэклог",
  todo: "К выполнению",
  inProgress: "В работе",
  review: "На проверке",
  done: "Готово",
};

const missing = () => Response.json({ detail: "board_not_found" }, { status: 404 });

const list = (): BoardsResponse => ({
  items: demo().boards.map((board) => board.summary),
  incoming: demo().incoming,
});

function createBoard(name: string, icon: BoardSummary["icon"], template: BoardTemplate): DemoBoard {
  const board: DemoBoard = {
    summary: {
      id: crypto.randomUUID(),
      name,
      icon,
      jira: null,
      incoming: false,
      task_count: 0,
      created_at: new Date().toISOString(),
    },
    columns: BOARD_TEMPLATES[template].map(({ name: title, kind }) => ({
      head: { id: crypto.randomUUID(), title: TEMPLATE_TITLES[title], kind, color: null, collapsed: false },
      cardIds: [],
    })),
    cards: {},
    revision: 1,
  };
  demo().boards.push(board);
  return board;
}

/** `/v1/boards`: the board switcher's list and the incoming counter. */
export const boardsRoute = {
  GET: () => JsonResponse.json<BoardsResponse>(list()),
  async POST(request: Request) {
    const body = (await request.json()) as { name: string; icon: BoardSummary["icon"]; template: BoardTemplate };
    return JsonResponse.json<BoardSummary>(createBoard(body.name, body.icon, body.template).summary, { status: 201 });
  },
};

/** `/v1/boards/incoming`: which board the incoming tasks go to. */
export const incomingRoute = {
  async PUT(request: Request) {
    const body = (await request.json()) as { board_id: string | null };
    demo().incoming = { ...demo().incoming, board_id: body.board_id };
    return JsonResponse.json<BoardsResponse>(list());
  },
};

/** `/v1/boards/{id}`: one board with its columns and cards. */
export const boardRoute = {
  async GET(_request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    return board ? JsonResponse.json(boardDetail(board)) : missing();
  },
  async PATCH(request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    if (!board) return missing();
    const body = (await request.json()) as { name?: string | null; icon?: BoardSummary["icon"] | null };
    if (body.name) board.summary.name = body.name;
    if (body.icon) board.summary.icon = body.icon;
    return JsonResponse.json<BoardSummary>(board.summary);
  },
  async DELETE(_request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const state = demo();
    state.boards = state.boards.filter((board) => board.summary.id !== board_id);
    return new Response(null, { status: 204 });
  },
};

/** `/v1/boards/{id}/layout`: column order and card order after a drag. */
export const layoutRoute = {
  async PUT(request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    if (!board) return missing();
    const body = (await request.json()) as { columns: { id: string; title: string; task_ids: string[] }[] };
    board.columns = body.columns.map(({ id, title, task_ids }) => {
      const head = board.columns.find((column) => column.head.id === id)?.head;
      return {
        head: { ...(head ?? { id, title, kind: "todo" as const, color: null, collapsed: false }), title },
        cardIds: task_ids.filter((taskId) => board.cards[taskId]),
      };
    });
    touch(board);
    return new Response(null, { status: 204 });
  },
};

/** `/v1/boards/{id}/sync`: Jira's own sync; the demo has no Jira connection. */
export const syncRoute = {
  async POST(_request: Request, { params }: { params: Promise<{ board_id: string }> }) {
    const { board_id } = await params;
    const board = findBoard(board_id);
    return board ? JsonResponse.json<BoardSummary>(board.summary) : missing();
  },
};

/** `/v1/boards/jira/available`: no Jira in the demo. */
export const jiraAvailableRoute = {
  GET: () => JsonResponse.json({ connected: false, account: null, items: [] }),
};

/** `/v1/boards/jira`: connecting a Jira board needs the real backend. */
export const jiraConnectRoute = {
  POST: () => Response.json({ detail: "jira_unavailable" }, { status: 501 }),
};
