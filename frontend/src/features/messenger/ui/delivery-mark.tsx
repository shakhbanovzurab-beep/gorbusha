import { Check, CheckCheck, CircleAlert, Clock3, Loader2 } from "lucide-react";

import type { Message } from "../domain/types";

/** Where an own message is: failed, uploading, on its way, delivered or read. */
export function DeliveryMark({ message }: { message: Message }) {
  if (message.failed) return <CircleAlert className="size-3.5 shrink-0 text-destructive" aria-label="Не отправлено" />;
  if (message.uploading) return <Loader2 className="size-3.5 shrink-0 animate-spin" aria-label="Загружается" />;
  if (message.seq === undefined) return <Clock3 className="size-3 shrink-0" aria-label="Отправляется" />;
  if (message.read) return <CheckCheck className="size-3.5 shrink-0" aria-label="Прочитано" />;
  return <Check className="size-3.5 shrink-0" aria-label="Отправлено" />;
}
