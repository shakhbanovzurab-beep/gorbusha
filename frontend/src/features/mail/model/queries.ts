import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { draftsApi } from "../api/drafts-api";
import { leoMailApi } from "../api/leo-mail-api";
import { type ListQuery, mailApi, portalRole } from "../api/mail-api";
import { threaded } from "../domain/places";
import type { MailFilters, MailPlace } from "../domain/types";

const PAGE = 50;

/** Ключи кэша почты: всё под ["mail", роль кабинета], чтобы одно событие обновляло нужное. */
export const mailKeys = {
  all: () => ["mail", portalRole()] as const,
  mailbox: () => [...mailKeys.all(), "mailbox"] as const,
  folders: () => [...mailKeys.all(), "folders"] as const,
  labels: () => [...mailKeys.all(), "labels"] as const,
  counts: () => [...mailKeys.all(), "counts"] as const,
  lists: () => [...mailKeys.all(), "list"] as const,
  list: (place: MailPlace, filters: MailFilters) => [...mailKeys.lists(), place, filters] as const,
  thread: (id: string) => [...mailKeys.all(), "thread", id] as const,
  waiting: () => [...mailKeys.all(), "waiting"] as const,
  reading: (id: string) => [...mailKeys.all(), "reading", id] as const,
  drafts: () => [...mailKeys.all(), "drafts"] as const,
};

export const useMailbox = () => useQuery({ queryKey: mailKeys.mailbox(), queryFn: mailApi.mailbox, retry: false });
export const useFolders = () => useQuery({ queryKey: mailKeys.folders(), queryFn: mailApi.folders });
export const useLabels = () => useQuery({ queryKey: mailKeys.labels(), queryFn: mailApi.labels });
export const useCounts = () => useQuery({ queryKey: mailKeys.counts(), queryFn: mailApi.counts });
export const useWaiting = () => useQuery({ queryKey: mailKeys.waiting(), queryFn: leoMailApi.waiting });
export const useDrafts = () => useQuery({ queryKey: mailKeys.drafts(), queryFn: draftsApi.list });

/** Что спросить у API для места боковой панели и фильтров поиска. */
export function listQuery(place: MailPlace, filters: MailFilters): ListQuery {
  const searching = Object.values(filters).some((value) => value !== undefined && value !== "");
  const base: ListQuery = { ...filters, view: "all", limit: PAGE, threads: !searching && threaded(place) };
  if (place.kind === "view") return { ...base, view: searching && place.view === "inbox" ? "all" : place.view };
  if (place.kind === "folder") return { ...base, view: "folder", folder_id: place.folderId };
  if (place.kind === "label") return { ...base, view: "label", label_id: place.labelId };
  return base;
}

/** Письма места страницами по 50; следующая страница — по курсору, без пропусков и повторов. */
export function useMessages(place: MailPlace, filters: MailFilters) {
  const enabled = place.kind !== "waiting" && place.kind !== "drafts";
  return useInfiniteQuery({
    queryKey: mailKeys.list(place, filters),
    queryFn: ({ pageParam }) => mailApi.list({ ...listQuery(place, filters), cursor: pageParam ?? undefined }),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    enabled,
  });
}

export const useThread = (id: string | null) =>
  useQuery({ queryKey: mailKeys.thread(id ?? ""), queryFn: () => mailApi.thread(id ?? ""), enabled: id !== null });

/** Чтение Leo: 404, пока Leo не прочитал письмо, — это «ещё нет», не ошибка. */
export const useReading = (id: string | null) =>
  useQuery({
    queryKey: mailKeys.reading(id ?? ""),
    queryFn: () => leoMailApi.reading(id ?? "").catch(() => null),
    enabled: id !== null,
  });
