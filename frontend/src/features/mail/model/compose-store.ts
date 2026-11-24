import { create } from "zustand";

import type { ComposeAttachment, ComposeDraft } from "../domain/compose";
import { emptyCompose } from "../domain/compose";

type ComposeStore = {
  open: boolean;
  draft: ComposeDraft;
  openCompose: (draft: ComposeDraft) => void;
  closeCompose: () => void;
  setDraft: (draft: ComposeDraft) => void;
  addAttachments: (attachments: ComposeAttachment[]) => void;
  removeAttachment: (id: string) => void;
};

/** The one composer, opened from the sidebar, the reader, or a reply. */
const useComposeStore = create<ComposeStore>((set) => ({
  open: false,
  draft: emptyCompose(),
  openCompose: (draft) => set({ open: true, draft }),
  closeCompose: () => set({ open: false }),
  setDraft: (draft) => set({ draft }),
  addAttachments: (attachments) =>
    set((state) => ({
      draft: { ...state.draft, attachments: [...state.draft.attachments, ...attachments] },
    })),
  removeAttachment: (id) =>
    set((state) => ({
      draft: {
        ...state.draft,
        attachments: state.draft.attachments.filter((item) => item.id !== id),
      },
    })),
}));

export function useCompose() {
  const open = useComposeStore((state) => state.open);
  const draft = useComposeStore((state) => state.draft);
  const openCompose = useComposeStore((state) => state.openCompose);
  const closeCompose = useComposeStore((state) => state.closeCompose);
  const setDraft = useComposeStore((state) => state.setDraft);
  const addAttachments = useComposeStore((state) => state.addAttachments);
  const removeAttachment = useComposeStore((state) => state.removeAttachment);

  return { open, draft, openCompose, closeCompose, setDraft, addAttachments, removeAttachment };
}
