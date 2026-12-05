import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  actOnAccount,
  createSupplier,
  listUsers,
  readUser,
  searchUsers,
  type SupplierDraft,
} from "../api/users-api";
import type { AccountAction, AdminUser, AdminUserCard } from "../domain/contract";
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
  });
  const users: AdminUser[] = query.data?.pages.flatMap((page) => page.items) ?? [];
  return { ...query, users };
}

/** Карточка аккаунта. Права и состояние читаются при каждом открытии: блокировка видна сразу. */
export function useUserCard(id: string) {
  return useQuery({ queryKey: cardKey(id), queryFn: () => readUser(id), refetchOnWindowFocus: true });
}

/** The operator creates a supplier login; the directory is re-read after it. */
export function useCreateSupplier() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (draft: SupplierDraft) => createSupplier(draft),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: USERS_KEY });
      toast.success("Поставщик создан", {
        description: "Передайте владельцу email и пароль: вход уже подтверждён.",
      });
    },
    onError: (error: unknown) => {
      toast.error("Не удалось создать поставщика", { description: String(error) });
    },
  });
}

const DONE: Record<AccountAction, { title: string; description: string }> = {
  block: {
    title: "Аккаунт заблокирован",
    description: "Портал и команда этого аккаунта закрыты; другое аккаунт человека не затронуто.",
  },
  unblock: { title: "Аккаунт разблокирован", description: "Человек снова может работать в этом аккаунте." },
};

/** Account block and unblock: the card and the directory are re-read after the action. */
export function useAccountAction(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ action, reasonCode }: { action: AccountAction; reasonCode: string }) => {
      const card = client.getQueryData<AdminUserCard>(cardKey(id));
      const accountId = card?.user.company_id;
      if (!accountId) throw new Error("account_missing");
      await actOnAccount(accountId, action, reasonCode);
    },
    onSuccess: (_, { action }) => {
      void client.invalidateQueries({ queryKey: cardKey(id) });
      void client.invalidateQueries({ queryKey: USERS_KEY });
      toast.success(DONE[action].title, { description: DONE[action].description });
    },
  });
}
