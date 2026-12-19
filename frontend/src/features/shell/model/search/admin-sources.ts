import { aiModelsApi } from "@/features/admin-ai-models/api/ai-models-api";
import { complaintsApi } from "@/features/admin-complaints/api/complaints-api";
import { plansApi } from "@/features/admin-plans/api/plans-api";
import { supportApi } from "@/features/admin-support/api/support-api";
import { searchUsers } from "@/features/admin-users/api/users-api";
import { userSearchOf } from "@/features/admin-users/domain/search";
import { matchesSearch } from "@/lib/search/match";

import { adminDashboardSource } from "./admin-dashboard-source";
import { adminLivekitSource } from "./admin-livekit-source";
import type { GlobalHit, GlobalSource } from "./types";

/** The operator's screens: dashboard, people, support, complaints, plans and models. */
export function adminSources(): GlobalSource[] {
  return [
    adminDashboardSource(),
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
        const [plansResult, promosResult] = await Promise.allSettled([plansApi.listPlans(), plansApi.listPromoCodes()]);
        if (plansResult.status === "rejected" && promosResult.status === "rejected") {
          throw plansResult.reason;
        }
        const plans = plansResult.status === "fulfilled" ? plansResult.value.plans : [];
        const promos = promosResult.status === "fulfilled" ? promosResult.value.promo_codes : [];
        const planHits: GlobalHit[] = plans
          .filter((plan) => matchesSearch(query, [plan.name, plan.slug, plan.description]))
          .map((plan) => ({
            id: plan.id,
            source: "plans" as const,
            title: plan.name,
            subtitle: plan.slug,
            snippet: plan.description,
            href: "/admin/plans",
          }));
        const promoHits: GlobalHit[] = promos
          .filter((promo) => matchesSearch(query, [promo.code, promo.scope, promo.status]))
          .map((promo) => ({
            id: promo.id,
            source: "plans" as const,
            title: promo.code,
            subtitle: ["Промокод", promo.scope, promo.status].filter(Boolean).join(" · "),
            href: "/admin/plans",
            at: promo.created_at,
          }));
        return [...planHits, ...promoHits];
      },
    },
    {
      id: "models",
      search: async (query) => {
        const { models } = await aiModelsApi.list();
        return models
          .filter((model) => matchesSearch(query, [model.name, model.openrouter_id, model.provider]))
          .map((model) => ({
            id: model.id,
            source: "models" as const,
            title: model.name,
            subtitle: [model.provider, model.tier].filter(Boolean).join(" · "),
            href: "/admin/ai-models",
          }));
      },
    },
    adminLivekitSource(),
  ];
}
