import { toast } from "sonner";
import { create } from "zustand";

import { mailApi } from "../api/account-mail-api";
import type { Mail } from "../domain/mail";
import type { MailWords } from "./words";

type MailItemsStore = {
  items: Mail[];
  update: (id: string, patch: (mail: Mail) => Partial<Mail>) => void;
  replaceAll: (items: Mail[]) => void;
};

const useMailItemsStore = create<MailItemsStore>((set) => ({
  items: [],
  update: (id, patch) =>
    set((state) => ({ items: state.items.map((mail) => (mail.id === id ? { ...mail, ...patch(mail) } : mail)) })),
  replaceAll: (items) => set({ items }),
}));

export function useMailItems() {
  return useMailItemsStore((state) => state.items);
}

/** Replace the whole list, for the API hydrate. */
export const replaceMails = (items: Mail[]) => useMailItemsStore.getState().replaceAll(items);

/** Patch one message in place, for an optimistic action; the API hydrate settles it. */
export const updateMail = (id: string, patch: (mail: Mail) => Partial<Mail>) =>
  useMailItemsStore.getState().update(id, patch);

/** Mail actions that touch only this browser; the server-backed ones live in `use-mail-actions`. */
export const mailActions = {
  togglePinned: (id: string) => updateMail(id, (m) => ({ isPinned: !m.isPinned })),
  togglePriority: (id: string) => updateMail(id, (m) => ({ isPriority: !m.isPriority })),
  copySender: (mail: Mail, { mail: t }: MailWords) =>
    navigator.clipboard.writeText(mail.from.email).then(
      () => toast.success(t("toasts.senderCopied", { email: mail.from.email })),
      () => toast.error(t("toasts.senderCopyFailed")),
    ),
  /** Sends a reply through the account's SMTP; a refusal reopens the draft. */
  sendReply: (mail: Mail, { mail: t }: MailWords, text: string, onFailure?: () => void) => {
    const subject = mail.subject.toLowerCase().startsWith("re:") ? mail.subject : `Re: ${mail.subject}`;
    void mailApi
      .send({ to: [mail.from.email], cc: [], subject, text })
      .then(() => {
        updateMail(mail.id, () => ({
          repliedAt: new Date().toISOString(),
          isRead: true,
        }));
        toast.success(t("toasts.replySent", { name: mail.from.name }));
      })
      .catch(() => {
        toast.error(t("toasts.sendFailed"));
        onFailure?.();
      });
  },
};
