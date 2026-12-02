import { aiModelsApi } from "@/features/admin-ai-models/api/ai-models-api";
import { complaintsApi } from "@/features/admin-complaints/api/complaints-api";
import { plansApi } from "@/features/admin-plans/api/plans-api";
import { supportApi } from "@/features/admin-support/api/support-api";
import { searchUsers } from "@/features/admin-users/api/users-api";
import { userSearchOf } from "@/features/admin-users/domain/search";

import { HITS_PER_SOURCE } from "./helpers";
import type { GlobalHit, GlobalSource } from "./types";

const matches = (values: (string | null | undefined)[], query: string) => {
  const needle = query.trim().toLocaleLowerCase();
  return values.some((value) => value?.toLocaleLowerCase().includes(needle));
};

/** The operator's directory: people, support, complaints, plans and promo codes. */
export function adminSources(): GlobalSource[] {
  return [
    {
      id: "users",
      search: async (query) => {
        const search = userSearchOf(query) ?? { name: query.trim() };
        const page = await searchUsers(search, null);
        return page.items.map((user) => ({
          id: user.id,
          source: "users" as const,
          title: user.full_name || user.email,
          subtitle: [user.company, user.email].filter(Boolean).join(" · ") || undefined,
          href: `/admin/users/${user.id}`,
          at: user.last_login_at ?? user.created_at,
        }));
      },
    },
    {
      id: "support",
      search: async (query) => {
        const page = await supportApi.list("all", false, query);
        return page.conversations.map((conversation) => ({
          id: conversation.id,
          source: "support" as const,
          title: conversation.subject,
          subtitle: conversation.user.name,
          snippet: conversation.last_message.body,
          href: `/admin/support?ticket=${conversation.id}`,
          at: conversation.updated_at,
        }));
      },
    },
    {
      id: "complaints",
      search: async (query) => {
        const page = await complaintsApi.list("all", "all", query);
        return page.items.map((complaint) => ({
          id: complaint.id,
          source: "complaints" as const,
          title: `${complaint.reference} · ${complaint.reason}`,
          subtitle: [complaint.reporter_name, complaint.target_name].filter(Boolean).join(" → "),
          snippet: complaint.description,
          href: "/admin/complaints",
          at: complaint.created_at,
        }));
      },
    },
    {
      id: "plans",
      search: async (query) => {
        const { plans } = await plansApi.listPlans();
        const planHits: GlobalHit[] = plans
          .filter((plan) => matches([plan.name, plan.slug, plan.description], query))
          .map((plan) => ({
            id: plan.id,
            source: "plans" as const,
            title: plan.name,
            subtitle: plan.slug,
            snippet: plan.description,
            href: "/admin/plans",
          }));
        const { promo_codes: promos } = await plansApi.listPromos();
        const promoHits: GlobalHit[] = promos
          .filter((promo) => matches([promo.code], query))
          .map((promo) => ({
            id: promo.id,
            source: "plans" as const,
            title: promo.code,
            subtitle: promo.status,
            href: "/admin/plans",
          }));
        return [...planHits, ...promoHits].slice(0, HITS_PER_SOURCE);
      },
    },
    {
      id: "models",
      search: async (query) => {
        const { models } = await aiModelsApi.list();
        return models
          .filter((model) => matches([model.name, model.openrouter_id, model.provider], query))
          .map((model) => ({
            id: model.id,
            source: "models" as const,
            title: model.name,
            subtitle: [model.provider, model.tier].filter(Boolean).join(" · "),
            href: "/admin/ai-models",
          }));
      },
    },
  ];
}
