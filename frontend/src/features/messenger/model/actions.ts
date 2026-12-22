import { toast } from "sonner";

import { beforeSignOut } from "@/lib/before-sign-out";

import { currentAccount, listConversations } from "../api/messaging-api";
import { portalRole } from "../api/portal";
import { connectMessenger, disconnectMessenger } from "./connection";
import { clearDrafts, readDrafts } from "./drafts";
import { clearOutbox, holdOutbox } from "./outbox";
import { resumeOutbox } from "./send";
import type { GetMessenger, SetMessenger } from "./state";
import { conversationOf } from "./wire";

let starting = false;
let prepared = false;

const EMPTY = {
  chats: [],
  nextCursor: null,
  activeId: "",
  accountId: null,
  userId: null,
  drafts: {},
  connected: false,
};

/** Один раз на вкладку: замок очереди отправки и уборка следов перед выходом из аккаунта. */
function prepare(set: SetMessenger): void {
  if (prepared) return;
  prepared = true;
  holdOutbox();
  beforeSignOut(async () => {
    disconnectMessenger();
    clearDrafts();
    set({ ...EMPTY, status: "idle", role: null });
    await clearOutbox();
  });
}

/** Load the list once, open the socket and resume what closed tabs did not send. */
export async function initialize(set: SetMessenger, get: GetMessenger): Promise<void> {
  const role = portalRole();
  if (starting || get().status === "loading") return;
  if (get().status === "ready" && get().role === role) return;
  prepare(set);
  if (get().role !== null && get().role !== role) {
    disconnectMessenger();
    set(EMPTY);
  }
  starting = true;
  set({ status: "loading", role });
  try {
    const [account, page] = await Promise.all([currentAccount(), listConversations()]);
    set({
      chats: page.items.filter((row) => !row.hidden).map(conversationOf),
      nextCursor: page.next_cursor ?? null,
      accountId: account.account_id,
      drafts: readDrafts(account.account_id),
      status: "ready",
    });
    connectMessenger(set, get, account.account_id);
    void resumeOutbox(set, get, account.account_id);
  } catch (error) {
    set({ status: "error" });
    toast.error("Не удалось загрузить сообщения", { description: String(error) });
  } finally {
    starting = false;
  }
}
