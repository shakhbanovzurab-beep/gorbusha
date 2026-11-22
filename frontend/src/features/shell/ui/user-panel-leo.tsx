"use client";

import { useHubFromPath } from "@/features/hub/model/current-hub";
import { HubSignal } from "@/features/hub/ui/meeting/hub-signal";
import { AgentLeo } from "@/features/leo/ui/agent-leo";
import { SampleLeo } from "@/features/leo/ui/sample-leo";
import { usePathname } from "@/lib/navigation";

/**
 * Leo in the user panel: on a hub's page only within that hub (and it may open with the hub's one signal);
 * everywhere else in Personal. Hubs stay on the sample chat until they ship (agent step 20).
 */
export function UserPanelLeo() {
  const pathname = usePathname();
  const hub = useHubFromPath(pathname);
  // The messenger uses the whole surface; the floating button would cover the composer.
  if (pathname === "/app/messages" || pathname === "/store/messages") return null;
  if (hub)
    return <SampleLeo context={{ kind: "hub", id: hub.id, name: hub.name }} notice={<HubSignal hubId={hub.id} />} />;
  return <AgentLeo />;
}
