import { useEffect } from "react";

import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { draftsApi } from "../api/drafts-api";
import type { MailDraftBody } from "../domain/types";
import { composer } from "./composer-store";
import { mailKeys } from "./queries";

const AUTOSAVE_MS = 1_200;

/** Сохраняет черновик сейчас; конфликт версий (другая вкладка) подтягивает свежую версию сервера. */
export async function saveDraft(): Promise<string | null> {
  const { draftId, body, version, dirty } = composer.state();
  if (!draftId) return null;
  if (!dirty) return draftId;
  composer.clean();
  composer.saving(true);
  try {
    composer.saved(await draftsApi.save(draftId, body, version));
  } catch (error) {
    composer.saving(false);
    const fresh = await draftsApi.get(draftId).catch(() => null);
    if (fresh) composer.saved(fresh);
    composer.edit({});
    throw error;
  }
  return draftId;
}

/** Создаёт черновик на сервере и открывает окно письма. */
export async function openDraft(body: MailDraftBody) {
  const draft = await draftsApi.create(body);
  composer.load(draft);
  return draft;
}

/** Сохраняет черновик через паузу после последней правки; возвращает отписку, которая гасит и таймер. */
function autosave(onSaved: () => void, onFailed: () => void): () => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const unsubscribe = composer.subscribe((state, previous) => {
    if (state.body === previous.body || !state.dirty || !state.draftId) return;
    clearTimeout(timer);
    timer = setTimeout(() => saveDraft().then(onSaved, onFailed), AUTOSAVE_MS);
  });
  return () => {
    clearTimeout(timer);
    unsubscribe();
  };
}

/**
 * Автосохранение: через 1,2 с после последней правки, при скрытии вкладки и перед уходом со страницы. Пока на
 * сервере не всё, браузер спрашивает перед закрытием — текст не теряется.
 */
export function useDraftSync() {
  const client = useQueryClient();
  const t = useTranslations("mailCompose.compose");
  useEffect(
    () =>
      autosave(
        () => void client.invalidateQueries({ queryKey: mailKeys.drafts() }),
        () => toast.error(t("saveFailed")),
      ),
    [client, t],
  );

  useEffect(() => {
    const flush = () => {
      if (document.visibilityState === "hidden") void saveDraft().catch(() => undefined);
    };
    const guard = (event: BeforeUnloadEvent) => {
      if (!composer.state().dirty && composer.state().uploads.length === 0) return;
      void saveDraft().catch(() => undefined);
      event.preventDefault();
    };
    document.addEventListener("visibilitychange", flush);
    window.addEventListener("beforeunload", guard);
    return () => {
      document.removeEventListener("visibilitychange", flush);
      window.removeEventListener("beforeunload", guard);
    };
  }, []);
}
