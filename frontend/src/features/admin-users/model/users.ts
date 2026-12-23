import { type InfiniteData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { liveDomains } from "@/lib/api/query-domains";

import {
  actOnAccount,
  assignPassword,
  confirmPayment,
  deleteUser,
  listUsers,
  openAccount,
  readUser,
  searchUsers,
} from "../api/users-api";
import type { AccountDraft, AdminUser, BlockAction, UsersPage } from "../domain/contract";
import { mailboxSummary, openingProblem } from "../domain/mailbox";
import type { UserSearch } from "../domain/search";

const USERS_KEY = ["admin", "users"] as const;
const cardKey = (id: string) => ["admin", "user", id] as const;

/**
 * The account directory or a server search. With no query the whole list is shown, so the panel can account for
 * suppliers and shops; a valid email or name narrows it, and an unfinished query waits for another character.
 */
export function useUserSearch(search: UserSearch | null, directory: boolean) {
  const query = useInfiniteQuery({
    queryKey: [...USERS_KEY, search, directory],
    queryFn: ({ pageParam }) => (search ? searchUsers(search, pageParam) : listUsers(pageParam)),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => page.next_cursor,
    enabled: search !== null || directory,
    refetchOnWindowFocus: true,
    meta: liveDomains("admin-users"),
  });
  const users: AdminUser[] = query.data?.pages.flatMap((page) => page.items) ?? [];
  return { ...query, users };
}

/** Карточка аккаунта. Права и состояние читаются при каждом открытии: блокировка видна сразу. */
export function useUserCard(id: string) {
  return useQuery({
    queryKey: cardKey(id),
    queryFn: () => readUser(id),
    refetchOnWindowFocus: true,
    meta: liveDomains("admin-users"),
  });
}

/** The admin opens a supplier or a store login; the directory is re-read after it. */
export function useOpenAccount() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (draft: AccountDraft) => openAccount(draft),
    onSuccess: (opened, draft) => {
      void client.invalidateQueries({ queryKey: USERS_KEY });
      const login = draft.awaiting_payment
        ? "Когда примете оплату, нажмите «Оплата получена» в карточке: до этого магазин не сможет работать."
        : "Передайте владельцу email и пароль: вход уже подтверждён.";
      const mail = mailboxSummary(opened.mailbox);
      const notify = opened.mailbox?.error ? toast.warning : toast.success;
      notify(draft.kind === "supplier" ? "Поставщик создан" : "Магазин создан", {
        description: mail ? `${login} ${mail}` : login,
      });
    },
    onError: (error: unknown) => {
      const known = error instanceof ApiError ? openingProblem(error.code) : null;
      toast.error("Не удалось создать аккаунт", { description: known ?? String(error) });
    },
  });
}

/** The admin assigns a new password; the card is re-read, since every session of the person ended. */
export function useAssignPassword(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (password: string) => assignPassword(id, password),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: cardKey(id) });
      toast.success("Пароль выдан", { description: "Все сессии человека закрыты; передайте ему новый пароль." });
    },
    onError: (error: unknown) => {
      toast.error("Не удалось выдать пароль", { description: String(error) });
    },
  });
}

const DONE: Record<BlockAction, { title: string; description: string }> = {
  block: {
    title: "Аккаунт заблокирован",
    description: "Портал и команда этого аккаунта закрыты; другое аккаунт человека не затронуто.",
  },
  unblock: { title: "Аккаунт разблокирован", description: "Человек снова может работать в этом аккаунте." },
};

function accountIdOf(user: AdminUser): string {
  if (!user.company_id) throw new Error("account_missing");
  return user.company_id;
}

/** Account block and unblock from the card or the list: both are re-read after the action. */
export function useBlockAction(user: AdminUser) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ action, reasonCode }: { action: BlockAction; reasonCode: string }) =>
      actOnAccount(accountIdOf(user), action, reasonCode),
    onSuccess: (_, { action }) => {
      void client.invalidateQueries({ queryKey: cardKey(user.id) });
      void client.invalidateQueries({ queryKey: USERS_KEY });
      toast.success(DONE[action].title, { description: DONE[action].description });
    },
  });
}

/** Владелец платформы принял наличные: ожидающий аккаунт открывается (ADR 0123). */
export function useConfirmPayment(user: AdminUser) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => confirmPayment(accountIdOf(user)),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: cardKey(user.id) });
      void client.invalidateQueries({ queryKey: USERS_KEY });
      toast.success("Оплата отмечена", { description: "Аккаунт открыт: магазин может войти и работать." });
    },
  });
}

type UsersPages = InfiniteData<UsersPage, string | null>;

/**
 * Удаление без подтверждения, как просил владелец: строка исчезает сразу, сервер стирает данные в фоне.
 * При ошибке список возвращается к прежнему виду.
 */
export function useDeleteUser() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (user: AdminUser) => deleteUser(user.id),
    onMutate: async (user) => {
      await client.cancelQueries({ queryKey: USERS_KEY });
      const before = client.getQueriesData<UsersPages>({ queryKey: USERS_KEY });
      client.setQueriesData<UsersPages>({ queryKey: USERS_KEY }, (data) =>
        data
          ? {
              ...data,
              pages: data.pages.map((page) => ({ ...page, items: page.items.filter((item) => item.id !== user.id) })),
            }
          : data,
      );
      return { before };
    },
    onError: (error: unknown, _user, context) => {
      for (const [key, data] of context?.before ?? []) client.setQueryData(key, data);
      toast.error("Не удалось удалить аккаунт", { description: String(error) });
    },
    onSuccess: (_, user) => {
      client.removeQueries({ queryKey: cardKey(user.id) });
      toast.success("Аккаунт удалён", { description: `${user.email}: вход закрыт, данные стираются.` });
    },
    onSettled: () => void client.invalidateQueries({ queryKey: USERS_KEY }),
  });
}
