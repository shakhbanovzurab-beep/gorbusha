import { create } from "zustand";

import type { MailDraft, MailDraftBody, MailDraftFile } from "../domain/types";

export type WindowState = "open" | "minimized" | "maximized";

/** Файл, который сейчас уходит в бакет: до его прикрепления к черновику. */
export type Upload = { key: string; name: string; size: number; sent: number; failed: boolean };

type Composer = {
  window: WindowState | null;
  draftId: string | null;
  version: number;
  body: MailDraftBody;
  files: MailDraftFile[];
  uploads: Upload[];
  /** Изменения, которых ещё нет на сервере. */
  dirty: boolean;
  saving: boolean;
};

const EMPTY: MailDraftBody = {
  mode: "new",
  source_message_id: null,
  to: [],
  cc: [],
  bcc: [],
  subject: "",
  html: "",
  text: "",
};

const useComposerStore = create<Composer>(() => ({
  window: null,
  draftId: null,
  version: 0,
  body: EMPTY,
  files: [],
  uploads: [],
  dirty: false,
  saving: false,
}));

export const useComposer = <T>(select: (state: Composer) => T) => useComposerStore(select);

export const composer = {
  state: () => useComposerStore.getState(),
  /** Подписка на правки черновика вне React: автосохранение не зависит от отрисовки. */
  subscribe: (listener: (state: Composer, previous: Composer) => void) => useComposerStore.subscribe(listener),
  /** Открыть сохранённый черновик сервера. */
  load: (draft: MailDraft) =>
    useComposerStore.setState({
      window: "open",
      draftId: draft.id,
      version: draft.version,
      body: {
        mode: draft.mode as MailDraftBody["mode"],
        source_message_id: draft.source_message_id,
        to: draft.to,
        cc: draft.cc,
        bcc: draft.bcc,
        subject: draft.subject,
        html: draft.html,
        text: draft.text,
      },
      files: draft.files,
      uploads: [],
      dirty: false,
    }),
  edit: (patch: Partial<MailDraftBody>) =>
    useComposerStore.setState((state) => ({ body: { ...state.body, ...patch }, dirty: true })),
  saved: (draft: MailDraft) =>
    useComposerStore.setState((state) => ({
      version: draft.version,
      files: draft.files,
      dirty: state.dirty,
      saving: false,
    })),
  saving: (saving: boolean) => useComposerStore.setState({ saving }),
  clean: () => useComposerStore.setState({ dirty: false }),
  setWindow: (window: WindowState | null) => useComposerStore.setState({ window }),
  addFile: (file: MailDraftFile) => useComposerStore.setState((state) => ({ files: [...state.files, file] })),
  dropFile: (id: string) => useComposerStore.setState((state) => ({ files: state.files.filter((f) => f.id !== id) })),
  upload: (upload: Upload) => useComposerStore.setState((state) => ({ uploads: [...state.uploads, upload] })),
  progress: (key: string, patch: Partial<Upload>) =>
    useComposerStore.setState((state) => ({
      uploads: state.uploads.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    })),
  uploaded: (key: string) =>
    useComposerStore.setState((state) => ({ uploads: state.uploads.filter((item) => item.key !== key) })),
  reset: () =>
    useComposerStore.setState({
      window: null,
      draftId: null,
      version: 0,
      body: EMPTY,
      files: [],
      uploads: [],
      dirty: false,
      saving: false,
    }),
};
