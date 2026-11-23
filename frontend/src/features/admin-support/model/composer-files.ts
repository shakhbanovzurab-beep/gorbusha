import { toast } from "sonner";

import { MAX_ATTACHMENT_BYTES, MAX_ATTACHMENTS } from "../domain/contract";

/** Keeps files within the limits, saying what was skipped. */
export function addFiles(current: File[], incoming: File[]): File[] {
  const tooBig = incoming.filter((f) => f.size > MAX_ATTACHMENT_BYTES);
  if (tooBig.length > 0) toast.error(`Больше 20 МБ: ${tooBig.map((f) => f.name).join(", ")}`);
  const added = incoming.filter(
    (f) => f.size <= MAX_ATTACHMENT_BYTES && !current.some((c) => c.name === f.name && c.size === f.size),
  );
  const next = [...current, ...added];
  if (next.length > MAX_ATTACHMENTS) toast.error(`Можно прикрепить не больше ${MAX_ATTACHMENTS} файлов`);
  return next.slice(0, MAX_ATTACHMENTS);
}

/** The display metadata of files chosen for a message. */
export function metadataOf(files: File[]) {
  return files.map((file) => ({
    name: file.name,
    size_bytes: file.size,
    content_type: file.type || "application/octet-stream",
  }));
}
