import { livekitApi } from "@/features/admin-livekit/api/livekit-api";
import { matchesSearch } from "@/lib/search/match";

import type { GlobalHit, GlobalSource } from "./types";

const codecs = (video: string | null, audio: string | null) => [video, audio].filter(Boolean).join(" · ");
const NODE_LABELS: Record<string, string> = { serving: "Работает", down: "Недоступен" };
const EGRESS_LABELS: Record<string, string> = {
  starting: "Запускается",
  active: "Идёт запись",
  ending: "Завершается",
  complete: "Готово",
  failed: "Ошибка",
};
const statusLabel = (labels: Record<string, string>, status: string) => labels[status] ?? status;

/** The admin LiveKit screen: active rooms, egress jobs and nodes. */
export function adminLivekitSource(): GlobalSource {
  return {
    id: "livekit",
    search: async (query) => {
      const overview = await livekitApi.overview();
      const hits: GlobalHit[] = [];
      for (const room of overview.rooms) {
        const fields = [room.name, codecs(room.video_codec, room.audio_codec), room.recording ? "запись" : ""];
        if (!matchesSearch(query, fields)) continue;
        hits.push({
          id: `room:${room.name}`,
          source: "livekit",
          title: room.name,
          subtitle: `Активная комната · участников: ${room.num_participants}`,
          snippet: [room.recording ? "Запись" : null, codecs(room.video_codec, room.audio_codec)]
            .filter(Boolean)
            .join(" · "),
          href: "/admin/livekit",
          at: room.started_at,
        });
      }
      for (const job of overview.egress) {
        const label = statusLabel(EGRESS_LABELS, job.status);
        if (!matchesSearch(query, [job.room_name, job.id, label])) continue;
        hits.push({
          id: `egress:${job.id}`,
          source: "livekit",
          title: job.room_name,
          subtitle: `Запись и экспорт · ${label}`,
          snippet: job.id,
          href: "/admin/livekit",
          at: job.started_at ?? job.ended_at ?? undefined,
        });
      }
      for (const node of overview.nodes) {
        const label = statusLabel(NODE_LABELS, node.state);
        if (!matchesSearch(query, [node.id, label])) continue;
        hits.push({
          id: `node:${node.id}`,
          source: "livekit",
          title: node.id,
          subtitle: `Узел LiveKit · ${label}`,
          snippet: `Комнат: ${node.rooms} · участников: ${node.participants}`,
          href: "/admin/livekit",
        });
      }
      return hits;
    },
  };
}
