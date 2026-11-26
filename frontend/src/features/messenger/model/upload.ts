import { browserUploadPorts, uploadFile } from "@/lib/uploads/upload-file";

import type { MessageContent } from "../domain/types";

/** Drop a local preview URL once the stored message has its signed one. */
export function revokeAttachmentUrl(url: string | undefined): void {
  if (url?.startsWith("blob:")) URL.revokeObjectURL(url);
}

/** Upload one chat file straight to the bucket; the ready upload's id is the message's handle. */
export async function uploadAttachment(file: File, onSent: (bytes: number) => void = () => undefined): Promise<string> {
  return uploadFile(file, browserUploadPorts("message_attachment"), onSent);
}

/** The message a picked file sends, after its bytes are in the bucket. */
export async function attachmentMessage(file: File, kind: "image" | "video" | "document"): Promise<MessageContent> {
  const uploadId = await uploadAttachment(file);
  // The preview is revoked by revokeAttachmentUrl when the stored message replaces it.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  const url = URL.createObjectURL(file);
  if (kind === "document") return { kind, url, name: file.name, size: file.size, uploadId };
  return { kind, url, name: file.name, uploadId };
}

/** A finished recording at once: the bubble shows it while its bytes upload in the background. */
export function recordingContent(blob: Blob, seconds: number, mode: "voice" | "video"): MessageContent {
  const name = mode === "voice" ? "voice-message.webm" : "video-note.webm";
  const type = blob.type || (mode === "voice" ? "audio/webm" : "video/webm");
  const file = new File([blob], name, { type });
  // The preview is revoked by revokeAttachmentUrl when the stored message replaces it.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  const url = URL.createObjectURL(blob);
  return mode === "voice"
    ? { kind: "audio", url, duration: seconds, pending: file }
    : { kind: "videoNote", url, duration: seconds, pending: file };
}

/** The recording after its bytes are in the bucket: the upload's id is the message's handle. */
export async function uploaded(
  content: MessageContent,
  onProgress: (fraction: number) => void = () => undefined,
): Promise<MessageContent> {
  if (content.kind !== "audio" && content.kind !== "videoNote") return content;
  if (content.uploadId || !content.pending) return content;
  const size = Math.max(1, content.pending.size);
  const uploadId = await uploadAttachment(content.pending, (sent) => onProgress(Math.min(1, sent / size)));
  return { ...content, uploadId };
}
