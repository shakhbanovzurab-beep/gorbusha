import { useMemo } from "react";

import { useQuery } from "@tanstack/react-query";

import { complaintsApi } from "@/features/admin-complaints/api/complaints-api";
import { supportApi } from "@/features/admin-support/api/support-api";
import { listOrders as listSupplierOrders } from "@/features/commerce/api/orders-api";
import { mailApi } from "@/features/mail/api/account-mail-api";
import { listConversations } from "@/features/messenger/api/messaging-api";
import { listOrders as listStoreOrders } from "@/features/store-orders/api/orders-api";
import { listSales } from "@/features/store-sales/api/sales-api";
import type { Panel } from "@/lib/panel";

export type NavigationCounts = Record<string, number>;

const MAIL_SYNC_MS = 60_000;
let lastMailSync = 0;

/** Ask IMAP for new mail at most once a minute; the next count poll reads the folders. */
function mailFolders() {
  const now = Date.now();
  if (now - lastMailSync > MAIL_SYNC_MS) {
    lastMailSync = now;
    void mailApi.sync().catch(() => undefined);
  }
  return mailApi.folders();
}

const LIVE = {
  retry: false,
  refetchIntervalInBackground: true,
  refetchOnWindowFocus: true,
} as const;

function ordersQueryFor(panel: Panel) {
  return panel === "dashboard" ? listSupplierOrders : listStoreOrders;
}

function newOrdersOf(orders: { status: string }[] | undefined, supplier: boolean) {
  if (!orders) return 0;
  if (supplier) return orders.filter((order) => order.status === "sent").length;
  return orders.filter((order) => order.status !== "delivered" && order.status !== "cancelled").length;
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
    queryFn: listConversations,
    enabled: !admin,
    refetchInterval: 1_000,
    ...LIVE,
  });
  const mail = useQuery({
    queryKey: ["nav", "mail", panel],
    queryFn: mailFolders,
    enabled: !admin,
    refetchInterval: 5_000,
    ...LIVE,
  });
  const orders = useQuery({
    queryKey: ["nav", "orders", panel],
    queryFn: ordersQueryFor(panel),
    enabled: !admin,
    refetchInterval: 1_500,
    ...LIVE,
  });
  const sales = useQuery({
    queryKey: ["nav", "sales", panel],
    queryFn: () => listSales({ period: 30, limit: 200 }),
    enabled: store,
    refetchInterval: 3_000,
    ...LIVE,
  });
  const support = useQuery({
    queryKey: ["nav", "support"],
    queryFn: () => supportApi.list("open", false),
    enabled: admin,
    refetchInterval: 2_000,
    ...LIVE,
  });
  const complaints = useQuery({
    queryKey: ["nav", "complaints"],
    queryFn: () => complaintsApi.list("new", "all", ""),
    enabled: admin,
    refetchInterval: 3_000,
    ...LIVE,
  });

  const unreadMessages = conversations.data?.items.reduce((sum, row) => sum + row.counterpart.unread, 0) ?? 0;
  const unreadMail = mail.data?.find((folder) => folder.role === "inbox")?.unread ?? 0;
  const newOrders = newOrdersOf(orders.data, supplier);
  const pendingSales = sales.data?.items.filter((sale) => sale.status === "pending").length ?? 0;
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
