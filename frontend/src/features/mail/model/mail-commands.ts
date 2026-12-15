import { useMutation, useQueryClient } from "@tanstack/react-query";

import { draftsApi } from "../api/drafts-api";
import { mailApi } from "../api/mail-api";
import { composer } from "./composer-store";
import { mailKeys } from "./queries";

/** Проверить почту сейчас: синхронизация с сервером и перечитывание всех списков. */
export function useSyncNow(onError: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: mailApi.sync,
    onSuccess: () => client.invalidateQueries({ queryKey: mailKeys.all() }),
    onError,
  });
}

/** Ящик аккаунта, открытого до появления почты, создаётся при первом визите. */
export const ensureMailbox = () => mailApi.ensureMailbox();
/** Попросить провайдера снова: ящик создаётся заново (или получает новый пароль), если его не было. */
export const retryMailbox = () => mailApi.retryMailbox();

/** Черновик сервера в окне письма. */
export const openSavedDraft = (id: string) => draftsApi.get(id).then(composer.load);

export const deleteDraft = (id: string) => draftsApi.remove(id);

export const sendDraft = (id: string) => draftsApi.send(id);

/** Короткая ссылка, чтобы показать картинку черновика в редакторе. */
export const draftFileLink = (draftId: string, fileId: string) =>
  draftsApi.fileLink(draftId, fileId).then((link) => link.url);
