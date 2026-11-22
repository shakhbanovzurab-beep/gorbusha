import { type MockRoute, mockRoute } from "@/mocks/routing";

import {
  boardRoute,
  boardsRoute,
  incomingRoute,
  jiraAvailableRoute,
  jiraConnectRoute,
  layoutRoute,
  syncRoute,
} from "./boards-route";
import { cardRoute, cardsRoute } from "./cards-route";
import { columnRoute, columnsRoute } from "./columns-route";
import { commentsRoute, taskRoute, tasksDeleteRoute, todayRoute } from "./tasks-route";

/** The demo board behind `/v1/boards*` and `/v1/tasks*`, until the backend's tasks slice runs behind `dev:api`. */
export const handlers: MockRoute[] = [
  mockRoute("/v1/boards", boardsRoute, ["GET", "POST"]),
  mockRoute("/v1/boards/incoming", incomingRoute, ["PUT"]),
  mockRoute("/v1/boards/jira/available", jiraAvailableRoute, ["GET"]),
  mockRoute("/v1/boards/jira", jiraConnectRoute, ["POST"]),
  mockRoute("/v1/boards/:board_id", boardRoute, ["GET", "PATCH", "DELETE"]),
  mockRoute("/v1/boards/:board_id/layout", layoutRoute, ["PUT"]),
  mockRoute("/v1/boards/:board_id/sync", syncRoute, ["POST"]),
  mockRoute("/v1/boards/:board_id/columns", columnsRoute, ["POST"]),
  mockRoute("/v1/boards/:board_id/columns/:column_id", columnRoute, ["PATCH", "DELETE"]),
  mockRoute("/v1/boards/:board_id/cards", cardsRoute, ["POST"]),
  mockRoute("/v1/boards/:board_id/cards/:task_id", cardRoute, ["PATCH"]),
  mockRoute("/v1/tasks/today", todayRoute, ["GET"]),
  mockRoute("/v1/tasks/delete", tasksDeleteRoute, ["POST"]),
  mockRoute("/v1/tasks/:task_id", taskRoute, ["GET", "PATCH", "DELETE"]),
  mockRoute("/v1/tasks/:task_id/comments", commentsRoute, ["GET", "POST"]),
];
