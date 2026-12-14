import { useState } from "react";

import { toast } from "sonner";

import { useMessengerStore } from "../model/store";

export interface TranscriptState {
  open: boolean;
  loading: boolean;
  toggle: () => void;
}

/**
 * Telegram's «→A»: the first tap asks for the recording's text and opens it under the
 * recording, the next one folds it. A text made before opens at once.
 */
export function useTranscript(messageId: string | undefined, transcript: string | undefined): TranscriptState {
  const chatId = useMessengerStore((state) => state.activeId);
  const transcribe = useMessengerStore((state) => state.transcribe);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);

  const toggle = () => {
    if (loading || messageId === undefined) return;
    if (open || transcript !== undefined) {
      setOpen(!open);
      return;
    }
    setLoading(true);
    transcribe(chatId, messageId)
      .then(() => setOpen(true))
      .catch(() => toast.error("Не удалось расшифровать запись"))
      .finally(() => setLoading(false));
  };

  return { open, loading, toggle };
}
