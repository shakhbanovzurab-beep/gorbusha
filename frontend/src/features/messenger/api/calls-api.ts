import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

import { headers } from "./portal";

export type IceServers = components["schemas"]["IceServersOut"];

/** STUN и TURN с временными учётными данными; пустой список — ретранслятора у платформы нет. */
export async function readIceServers(): Promise<IceServers> {
  return dataOf(apiClient.GET("/v1/calls/ice-servers", { headers: headers() }));
}
