import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type {
  BoardCreate,
  BoardDetail,
  BoardPatch,
  BoardSummary,
  BoardsResponse,
  CardCreate,
  CardPatch,
  ColumnCreate,
  ColumnHead,
  ColumnPatch,
  IncomingTarget,
  JiraAvailable,
  JiraConnect,
  Layout,
} from "../domain/boards-contract";
import type { Card } from "../domain/tasks-contract";

/* Доски, колонки и карточки на `/v1/boards*` (план tasks §3.3, TK-D12). */

const PANEL = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

const board = (id: string) => ({ params: { path: { board_id: id } } });
const column = (id: string, columnId: string) => ({ params: { path: { board_id: id, column_id: columnId } } });
const card = (id: string, taskId: string) => ({ params: { path: { board_id: id, task_id: taskId } } });

export const boardsApi = {
  list: (): Promise<BoardsResponse> => dataOf(apiClient.GET("/v1/boards", { headers: PANEL() })),
  create: (body: BoardCreate): Promise<BoardSummary> =>
    dataOf(apiClient.POST("/v1/boards", { headers: PANEL(), body })),
  setIncoming: (body: IncomingTarget): Promise<BoardsResponse> =>
    dataOf(apiClient.PUT("/v1/boards/incoming", { headers: PANEL(), body })),
  get: (id: string): Promise<BoardDetail> =>
    dataOf(apiClient.GET("/v1/boards/{board_id}", { headers: PANEL(), ...board(id) })),
  patch: (id: string, body: BoardPatch): Promise<BoardSummary> =>
    dataOf(apiClient.PATCH("/v1/boards/{board_id}", { headers: PANEL(), ...board(id), body })),
  remove: (id: string): Promise<void> =>
    dataOf(apiClient.DELETE("/v1/boards/{board_id}", { headers: PANEL(), ...board(id) })),
  saveLayout: (id: string, body: Layout): Promise<void> =>
    dataOf(apiClient.PUT("/v1/boards/{board_id}/layout", { headers: PANEL(), ...board(id), body })),
  sync: (id: string): Promise<BoardSummary> =>
    dataOf(apiClient.POST("/v1/boards/{board_id}/sync", { headers: PANEL(), ...board(id) })),
  createColumn: (id: string, body: ColumnCreate): Promise<ColumnHead> =>
    dataOf(apiClient.POST("/v1/boards/{board_id}/columns", { headers: PANEL(), ...board(id), body })),
  patchColumn: (id: string, columnId: string, body: ColumnPatch): Promise<ColumnHead> =>
    dataOf(
      apiClient.PATCH("/v1/boards/{board_id}/columns/{column_id}", {
        headers: PANEL(),
        ...column(id, columnId),
        body,
      }),
    ),
  removeColumn: (id: string, columnId: string): Promise<void> =>
    dataOf(
      apiClient.DELETE("/v1/boards/{board_id}/columns/{column_id}", { headers: PANEL(), ...column(id, columnId) }),
    ),
  createCard: (id: string, body: CardCreate): Promise<Card> =>
    dataOf(apiClient.POST("/v1/boards/{board_id}/cards", { headers: PANEL(), ...board(id), body })),
  patchCard: (id: string, taskId: string, body: CardPatch): Promise<Card> =>
    dataOf(
      apiClient.PATCH("/v1/boards/{board_id}/cards/{task_id}", {
        headers: PANEL(),
        ...card(id, taskId),
        body,
      }),
    ),
  jiraAvailable: (): Promise<JiraAvailable> => dataOf(apiClient.GET("/v1/boards/jira/available")),
  connectJira: (body: JiraConnect): Promise<BoardSummary> => dataOf(apiClient.POST("/v1/boards/jira", { body })),
};
