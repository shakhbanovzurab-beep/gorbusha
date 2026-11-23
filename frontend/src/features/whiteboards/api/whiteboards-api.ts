import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";

import type { Scene, SceneDraft, Whiteboard } from "../domain/contract";

const panel = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

const at = (id: string) => ({ params: { path: { board_id: id } } });

export const whiteboardsApi = {
  list: (): Promise<Whiteboard[]> => dataOf(apiClient.GET("/v1/whiteboards", { headers: panel() })),
  create: (title: string): Promise<Whiteboard> =>
    dataOf(apiClient.POST("/v1/whiteboards", { headers: panel(), body: { title } })),
  rename: (id: string, title: string): Promise<Whiteboard> =>
    dataOf(apiClient.PATCH("/v1/whiteboards/{board_id}", { headers: panel(), ...at(id), body: { title } })),
  remove: (id: string): Promise<void> =>
    dataOf(apiClient.DELETE("/v1/whiteboards/{board_id}", { headers: panel(), ...at(id) })),
  duplicate: (id: string): Promise<Whiteboard> =>
    dataOf(apiClient.POST("/v1/whiteboards/{board_id}/duplicate", { headers: panel(), ...at(id) })),
  scene: (id: string): Promise<Scene> =>
    dataOf(apiClient.GET("/v1/whiteboards/{board_id}/scene", { headers: panel(), ...at(id) })),
  save: (id: string, body: SceneDraft): Promise<Scene> =>
    dataOf(apiClient.PUT("/v1/whiteboards/{board_id}/scene", { headers: panel(), ...at(id), body })),
};
