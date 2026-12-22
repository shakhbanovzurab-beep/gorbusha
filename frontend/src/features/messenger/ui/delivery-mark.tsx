import { CircleAlert, Clock3, Loader2 } from "lucide-react";

import type { MessageStatus } from "../domain/message-status";
import { DoubleCheck, SingleCheck } from "./check-marks";

/** Where an own message is: failed, uploading, on its way, sent, delivered or read. */
export function DeliveryMark({ status, uploading }: { status: MessageStatus; uploading?: boolean }) {
  if (status === "failed")
    return <CircleAlert className="size-3.5 shrink-0 text-destructive" role="img" aria-label="Не отправлено" />;
  if (uploading) return <Loader2 className="size-3.5 shrink-0 animate-spin" role="img" aria-label="Загружается" />;
  if (status === "sending") return <Clock3 className="size-3 shrink-0" role="img" aria-label="Отправляется" />;
  if (status === "read") return <DoubleCheck label="Прочитано" className="text-sky-600 dark:text-sky-400" />;
  if (status === "delivered") return <DoubleCheck label="Доставлено" />;
  return <SingleCheck label="Отправлено" />;
}
