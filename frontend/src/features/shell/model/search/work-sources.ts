import { calendarApi } from "@/features/calendar/api/calendar-api";
import { filesApi } from "@/features/file-manager/api/files-api";
import { tasksApi } from "@/features/kanban/api/tasks-api";
import { mailApi } from "@/features/mail/api/mail-api";
import { roomApi } from "@/features/meetings/api/room-api";
import { searchConversations } from "@/features/messenger/api/messaging-api";
import { notesApi } from "@/features/notes/api/notes-api";
import { supportApi } from "@/features/support/api/support-api";
import { whiteboardsApi } from "@/features/whiteboards/api/whiteboards-api";
import { matchesSearch } from "@/lib/search/match";

import { CANDIDATE_HITS } from "./helpers";
import type { GlobalHit, GlobalSource } from "./types";

const year = (offset: number) => {
  const date = new Date();
  date.setFullYear(date.getFullYear() + offset);
  return date;
};

/** Notes, tasks, files, mail, calendar, messages, live rooms, support and boards of one portal. */
export function workSources(panel: "dashboard" | "store"): GlobalSource[] {
  const base = panel === "store" ? "/store" : "/app";
  return [
    {
      id: "notes",
      search: async (query) => {
        const page = await notesApi.page({ limit: CANDIDATE_HITS, q: query });
        return page.items.map((card) => ({
          id: card.id,
          source: "notes" as const,
          title: card.title,
          subtitle: card.summary ?? card.key_points[0] ?? undefined,
          href: `${base}/notes/${card.id}`,
          at: card.started_at,
        }));
      },
    },
    {
      id: "tasks",
      search: async (query) => {
        const page = await tasksApi.search(query, CANDIDATE_HITS);
        return page.items.map((task) => ({
          id: task.id,
          source: "tasks" as const,
          title: task.title,
          subtitle: task.space?.workspace_name ?? task.assignee?.name ?? undefined,
          href: `${base}/kanban?task=${task.id}`,
          at: task.updated_at,
        }));
      },
    },
    {
      id: "files",
      search: async (query) => {
        const data = await filesApi.list(query);
        const folders = new Map(data.folders.map((folder) => [folder.id, folder.name]));
        const href = (folderId: string | null) =>
          folderId === null ? `${base}/file-manager` : `${base}/file-manager/folders/${folderId}`;
        const folderHits: GlobalHit[] = data.folders.map((folder) => ({
          id: folder.id,
          source: "files",
          title: folder.name,
          href: href(folder.id),
          at: folder.updated_at,
        }));
        const fileHits: GlobalHit[] = data.files.map((file) => ({
          id: file.id,
          source: "files",
          title: file.name,
          subtitle: file.folder_id === null ? undefined : folders.get(file.folder_id),
          href: href(file.folder_id),
          at: file.modified_at,
        }));
        return [...folderHits, ...fileHits];
      },
    },
    {
      id: "mail",
      search: async (query) => {
        const messages = await mailApi.search(query, CANDIDATE_HITS);
        return messages.map((message) => ({
          id: message.id,
          source: "mail" as const,
          title: message.subject || message.from_address,
          subtitle: message.from_name || message.from_address,
          snippet: message.snippet,
          href: `${base}/inbox`,
          at: message.sent_at,
        }));
      },
    },
    {
      id: "calendar",
      search: async (query) => {
        const events = await calendarApi.list(year(-5), year(5), query);
        return events.map((event) => ({
          id: event.occurrence_id,
          source: "calendar" as const,
          title: event.title,
          subtitle: event.category_name ?? undefined,
          snippet: event.description,
          href: `${base}/calendar?event=${encodeURIComponent(event.series_id ?? event.occurrence_id)}`,
          at: event.starts_at,
        }));
      },
    },
    {
      id: "messages",
      search: async (query) => {
        const page = await searchConversations(query);
        return page.items.map((conversation) => ({
          id: conversation.id,
          source: "messages" as const,
          title: conversation.counterpart.name,
          subtitle: conversation.counterpart.phone || undefined,
          snippet: conversation.last_message?.text ?? undefined,
          href: `${base}/messages?chat=${conversation.id}`,
          at: conversation.last_message?.at,
        }));
      },
    },
    {
      id: "meetings",
      search: async (query) => {
        const rooms = await roomApi.live();
        return rooms
          .filter((room) => matchesSearch(query, [room.title]))
          .map((room) => ({
            id: room.id,
            source: "meetings" as const,
            title: room.title ?? "",
            href: `${base}/meet/${room.link.split("/").at(-1) ?? ""}`,
            at: room.created_at,
          }));
      },
    },
    {
      id: "whiteboards",
      search: async (query) => {
        const boards = await whiteboardsApi.list();
        return boards
          .filter((board) => matchesSearch(query, [board.title]))
          .map((board) => ({
            id: board.id,
            source: "whiteboards" as const,
            title: board.title,
            href: `${base}/whiteboards/${board.id}`,
            at: board.updated_at,
          }));
      },
    },
    {
      id: "support",
      search: async (query) => {
        const page = await supportApi.list();
        return page.tickets
          .filter((ticket) =>
            matchesSearch(query, [`#${ticket.number}`, ticket.subject, ticket.last_message, ticket.category]),
          )
          .map((ticket) => ({
            id: ticket.id,
            source: "support" as const,
            title: ticket.subject,
            snippet: ticket.last_message,
            href: `${base}/support`,
            at: ticket.updated_at,
          }));
      },
    },
  ];
}
