import { useEffect } from "react";

import { useQueryClient } from "@tanstack/react-query";

import { listenMail, type MailFrame } from "../api/mail-events";
import { mailKeys } from "./queries";

/**
 * Держит живой поток почты, пока открыт ящик: новое письмо, изменения с другого устройства и чтения Leo обновляют
 * только затронутые запросы. После разрыва — перечитывание всего, потому что кадры разрыва потеряны.
 */
export function useMailLive(enabled: boolean) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled) return;
    const refresh = (keys: readonly (readonly unknown[])[]) => {
      for (const queryKey of keys) void client.invalidateQueries({ queryKey });
    };
    const onFrame = (frame: MailFrame) => {
      if (frame.type === "mail.changed" || frame.type === "mail.sent") {
        refresh([mailKeys.lists(), mailKeys.folders(), mailKeys.counts(), mailKeys.waiting(), mailKeys.labels()]);
        void client.invalidateQueries({ queryKey: [...mailKeys.all(), "thread"] });
      } else if (frame.type === "mail.reading" && frame.message_id) {
        refresh([mailKeys.reading(frame.message_id), mailKeys.waiting(), mailKeys.counts(), mailKeys.lists()]);
      } else if (frame.type === "mail.attention") {
        refresh([mailKeys.waiting(), mailKeys.counts()]);
      }
    };
    return listenMail(onFrame, () => refresh([mailKeys.all()]));
  }, [client, enabled]);
}
