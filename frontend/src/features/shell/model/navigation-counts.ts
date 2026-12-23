import { useMemo } from "react";

import { useQuery } from "@tanstack/react-query";

import { complaintsApi } from "@/features/admin-complaints/api/complaints-api";
import { supportApi } from "@/features/admin-support/api/support-api";
import { countOrders as countSupplierOrders } from "@/features/commerce/api/orders-api";
import { mailApi } from "@/features/mail/api/mail-api";
import { listConversations } from "@/features/messenger/api/messaging-api";
import { countOrders as countStoreOrders, type OrderCounts } from "@/features/store-orders/api/orders-api";
import { listSales } from "@/features/store-sales/api/sales-api";
import { liveDomains } from "@/lib/api/query-domains";
import type { Panel } from "@/lib/panel";

export type NavigationCounts = Record<string, number>;

/** Папки ящика со счётчиками: новые письма приносит наблюдатель IMAP IDLE на сервере, синхронизировать не нужно. */
function mailFolders() {
  return mailApi.folders();
}

const LIVE = {
  retry: false,
  refetchIntervalInBackground: false,
  refetchOnWindowFocus: true,
} as const;

function ordersQueryFor(panel: Panel) {
  return panel === "dashboard" ? countSupplierOrders : countStoreOrders;
}

/** Поставщика ждут новые заказы, магазин — все, что ещё в пути к нему. */
function newOrdersOf(counts: OrderCounts | undefined, supplier: boolean) {
  if (!counts) return 0;
  return supplier ? counts.sent : counts.sent + counts.processing + counts.packed + counts.shipped;
}

function readyOf(
  panel: Panel,
  sources: {
    conversations: { isFetched: boolean };
    mail: { isFetched: boolean };
    orders: { isFetched: boolean };
    sales: { isFetched: boolean };
    support: { isFetched: boolean };
    complaints: { isFetched: boolean };
  },
) {
  if (panel === "admin") return sources.support.isFetched && sources.complaints.isFetched;
  const base = sources.conversations.isFetched && sources.mail.isFetched && sources.orders.isFetched;
  return panel === "store" ? base && sources.sales.isFetched : base;
}

/**
 * The live counters beside sections that carry a queue: messages, orders, sales, mail and support.
 * A failed source stays silent instead of breaking the sidebar.
 */
export function useNavigationCounts(panel: Panel): { counts: NavigationCounts; ready: boolean } {
  const supplier = panel === "dashboard";
  const store = panel === "store";
  const admin = panel === "admin";

  const conversations = useQuery({
    queryKey: ["nav", "conversations", panel],
    meta: liveDomains("messages"),
    queryFn: () => listConversations(),
    enabled: !admin,
    // Новое сообщение перечитывает счётчик само (messenger/model/global-calls.ts); опрос — на случай обрыва.
    refetchInterval: 60_000,
    ...LIVE,
  });
  const mail = useQuery({
    queryKey: ["nav", "mail", panel],
    meta: liveDomains("mail"),
    queryFn: mailFolders,
    enabled: !admin,
    refetchInterval: 30_000,
    ...LIVE,
  });
  const orders = useQuery({
    queryKey: ["nav", "orders", panel],
    meta: liveDomains("orders"),
    queryFn: ordersQueryFor(panel),
    enabled: !admin,
    // Новый заказ и смену статуса сразу приносит живой поток (use-orders-live.ts); опрос — на случай обрыва.
    refetchInterval: 60_000,
    ...LIVE,
  });
  const sales = useQuery({
    queryKey: ["nav", "sales", panel],
    meta: liveDomains("sales"),
    queryFn: () => listSales({ period: 30, limit: 1 }),
    enabled: store,
    refetchInterval: 30_000,
    ...LIVE,
  });
  const support = useQuery({
    queryKey: ["nav", "support"],
    meta: liveDomains("admin-support", "support"),
    queryFn: () => supportApi.list("open", false),
    enabled: admin,
    refetchInterval: 15_000,
    ...LIVE,
  });
  const complaints = useQuery({
    queryKey: ["nav", "complaints"],
    meta: liveDomains("admin-complaints", "complaints"),
    queryFn: () => complaintsApi.list("new", "all", ""),
    enabled: admin,
    refetchInterval: 30_000,
    ...LIVE,
  });

  const unreadMessages = conversations.data?.items.reduce((sum, row) => sum + row.counterpart.unread, 0) ?? 0;
  const unreadMail = mail.data?.find((folder) => folder.role === "inbox")?.unread ?? 0;
  const newOrders = newOrdersOf(orders.data, supplier);
  const pendingSales = sales.data?.totals.pending_count ?? 0;
  const openSupport = support.data?.counts.open ?? 0;
  const newComplaints = complaints.data?.counts.new ?? 0;
  const ready = readyOf(panel, { conversations, mail, orders, sales, support, complaints });

  const counts = useMemo<NavigationCounts>(() => {
    const counts: NavigationCounts = {};
    if (admin) {
      counts.support = openSupport;
      counts.complaints = newComplaints;
    } else if (store) {
      counts["store-messages"] = unreadMessages;
      counts["store-orders"] = newOrders;
      counts["store-sales"] = pendingSales;
      counts["store-mail"] = unreadMail;
    } else {
      counts.messages = unreadMessages;
      counts.orders = newOrders;
      counts.mail = unreadMail;
    }
    return counts;
  }, [admin, store, unreadMessages, newOrders, pendingSales, unreadMail, openSupport, newComplaints]);

  return { counts, ready };
}
