import type { QueryClient } from "@tanstack/react-query";

import type { AgentRoutes } from "../api/agent-api";
import type { ClarificationAnswer, LeoClarification } from "../domain/clarification";
import { messagesKey } from "./agent-thread";
import { followRun } from "./run-follower";

/** Отправить ответ на вопрос и повести поток того же прогона до конца задачи. */
export async function answerClarification(
  routes: AgentRoutes,
  queryClient: QueryClient,
  clarification: LeoClarification,
  answer: ClarificationAnswer,
): Promise<void> {
  const updated = await routes.answerClarification(clarification.id, answer);
  await queryClient.invalidateQueries({ queryKey: messagesKey(updated.thread_id) });
  void followRun(updated.run_id, updated.id, routes);
}
