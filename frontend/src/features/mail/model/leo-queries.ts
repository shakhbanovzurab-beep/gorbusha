import { useQuery } from "@tanstack/react-query";

import { leoMailApi } from "../api/leo-mail-api";
import type { DocumentAnalysis, RewriteTask, ThreadAnalysis } from "../domain/types";
import { mailKeys } from "./queries";

/** Разбор переписки Leo: спрашивается, когда открыт диалог, и держится 5 минут. */
export const useThreadAnalysis = (messageId: string | null) =>
  useQuery({
    queryKey: [...mailKeys.all(), "analysis", messageId],
    queryFn: () => leoMailApi.thread(messageId ?? "") as Promise<ThreadAnalysis>,
    enabled: messageId !== null,
    staleTime: 5 * 60_000,
    retry: false,
  });

/** Разбор документа из письма: файл не меняется, поэтому ответ держится полчаса. */
export const useDocumentAnalysis = (attachmentId: string | null) =>
  useQuery({
    queryKey: [...mailKeys.all(), "document", attachmentId],
    queryFn: () => leoMailApi.document(attachmentId ?? "") as Promise<DocumentAnalysis>,
    enabled: attachmentId !== null,
    staleTime: 30 * 60_000,
    retry: false,
  });

/** Ответ Leo на заданный вопрос по всей почте; null — вопроса ещё нет. */
export const useAskLeo = (question: string | null) =>
  useQuery({
    queryKey: [...mailKeys.all(), "ask", question],
    queryFn: () => leoMailApi.ask(question ?? ""),
    enabled: question !== null,
    staleTime: 60_000,
    retry: false,
  });

/** Текст редактора, переписанный Leo. */
export const rewriteText = (text: string, task: RewriteTask, language?: string) =>
  leoMailApi.rewrite(text, task, language).then((answer) => answer.text);
