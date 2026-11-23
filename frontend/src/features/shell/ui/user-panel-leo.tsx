"use client";

import { useQuery } from "@tanstack/react-query";

import { type LeoContext, PERSONAL_CONTEXT } from "@/features/leo/domain/context";
import { AgentLeo } from "@/features/leo/ui/agent-leo";
import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import { usePathname } from "@/lib/navigation";

type Account = { account_id: string; name: string };

/** The account the panel acts for; Leo's context is that account, not a demo workspace. */
function useAccountContext(): LeoContext {
  const role = usePathname().startsWith("/store") ? "store" : "supplier";
  const query = useQuery({
    queryKey: ["account", "leo", role],
    queryFn: () => dataOf<Account>(apiClient.GET("/v1/account", { headers: { "X-Portal-Role": role } })),
    retry: false,
  });
  return query.data?.account_id
    ? { kind: "workspace", id: query.data.account_id, name: query.data.name }
    : PERSONAL_CONTEXT;
}

/**
 * Leo in the user panel: the account's conversation. The messenger uses the whole surface, so the
 * floating button does not cover its composer.
 */
export function UserPanelLeo() {
  const pathname = usePathname();
  const context = useAccountContext();
  if (pathname === "/app/messages" || pathname === "/store/messages") return null;
  return <AgentLeo context={context} />;
}
