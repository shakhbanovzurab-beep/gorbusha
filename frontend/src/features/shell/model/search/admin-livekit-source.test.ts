import { describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ overview: vi.fn() }));

vi.mock("@/features/admin-livekit/api/livekit-api", () => ({
  livekitApi: api,
}));

import { adminLivekitSource } from "./admin-livekit-source";

describe("admin LiveKit search source", () => {
  it("finds active rooms, egress jobs and nodes", async () => {
    api.overview.mockResolvedValue({
      server: { url: null, started_at: null, health: "healthy", api_key_configured: true },
      stats: {
        active_rooms: 1,
        participants: 2,
        published_tracks: null,
        bandwidth_in_mbps: null,
        bandwidth_out_mbps: null,
        active_egress: 1,
      },
      history: [],
      nodes: [
        { id: "node-alpha", cpu_percent: null, memory_percent: null, rooms: 1, participants: 2, state: "serving" },
      ],
      rooms: [
        {
          name: "room-alpha",
          started_at: "2026-12-19T10:00:00Z",
          num_participants: 2,
          recording: true,
          video_codec: "vp8",
          audio_codec: "opus",
        },
      ],
      egress: [
        {
          id: "egress-1",
          room_name: "room-alpha",
          status: "active",
          started_at: "2026-12-19T10:01:00Z",
          ended_at: null,
          file_size_bytes: null,
        },
      ],
      updated_at: "2026-12-19T10:02:00Z",
    });

    const source = adminLivekitSource();
    const roomHits = await source.search("room-alpha");
    const egressHits = await source.search("egress-1");
    const nodeHits = await source.search("node-alpha");

    expect(roomHits.map((hit) => hit.id)).toContain("room:room-alpha");
    expect(egressHits.map((hit) => hit.id)).toEqual(["egress:egress-1"]);
    expect(nodeHits.map((hit) => hit.id)).toEqual(["node:node-alpha"]);
    expect(roomHits[0]).toMatchObject({
      source: "livekit",
      title: "room-alpha",
      href: "/admin/livekit",
    });
  });
});
