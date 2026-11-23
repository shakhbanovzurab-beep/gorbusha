"use client";

import { AgentLeo } from "@/features/leo/ui/agent-leo";
import { usePathname } from "@/lib/navigation";

/**
 * Leo in the user panel: always the account's agent. The messenger uses the whole surface, so the
 * floating button does not cover its composer.
 */
export function UserPanelLeo() {
  const pathname = usePathname();
  if (pathname === "/app/messages" || pathname === "/store/messages") return null;
  return <AgentLeo />;
}
