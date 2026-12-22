import { browserUploadPorts, uploadFile } from "@/lib/uploads/upload-file";

import type { Message, MessageContent } from "../domain/types";

/** Drop a local preview URL once the stored message has its signed one. */
export function revokeAttachmentUrl(url: string | undefined): void {
  if (url?.startsWith("blob:")) URL.revokeObjectURL(url);
}

/** Upload one chat file straight to the bucket; the ready upload's id is the message's handle. */
export async function uploadAttachment(file: File, onSent: (bytes: number) => void = () => undefined): Promise<string> {
  return uploadFile(file, browserUploadPorts("message_attachment"), onSent);
}

/** A picked file at once: the bubble shows its local preview while the bytes upload behind it. */
export function fileContent(file: File, kind: "image" | "video" | "document", caption?: string): MessageContent {
  // The preview is revoked by revokeAttachmentUrl when the stored message replaces it.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  const url = URL.createObjectURL(file);
  if (kind === "document") return { kind, url, name: file.name, size: file.size, caption, pending: file };
  return { kind, url, name: file.name, caption, pending: file };
}

/** The file name a recording is stored under: its extension follows the browser's container. */
export function recordingName(mode: "voice" | "video", type: string): string {
  const base = mode === "voice" ? "voice-message" : "video-note";
  if (type.includes("mp4")) return `${base}.${mode === "voice" ? "m4a" : "mp4"}`;
  if (type.includes("ogg")) return `${base}.ogg`;
  return `${base}.webm`;
}

/** A finished recording at once: the bubble shows it while its bytes upload in the background. */
export function recordingContent(
  blob: Blob,
  seconds: number,
  mode: "voice" | "video",
  waveform: number[] | null = null,
): MessageContent {
  const type = blob.type || (mode === "voice" ? "audio/webm" : "video/webm");
  const file = new File([blob], recordingName(mode, type), { type });
  // The preview is revoked by revokeAttachmentUrl when the stored message replaces it.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  const url = URL.createObjectURL(blob);
  return mode === "voice"
    ? { kind: "audio", url, duration: seconds, pending: file, ...(waveform ? { waveform } : {}) }
    : { kind: "videoNote", url, duration: seconds, pending: file };
}

/** Сообщение, поднятое с диска: превью его файла создаётся заново, прежняя ссылка умерла с вкладкой. */
export function withPreview(message: Message): Message {
  if (!("pending" in message) || !message.pending) return message;
  // Ссылку отзовёт revokeAttachmentUrl, когда сообщение уйдёт с экрана.
  // react-doctor-disable-next-line react-doctor/no-create-object-url-without-revoke
  return { ...message, url: URL.createObjectURL(message.pending) };
}

/** Whether the content still has local bytes to upload before it can be sent. */
export function hasPendingBytes(content: MessageContent): boolean {
  return "pending" in content && content.pending !== undefined && !content.uploadId;
}

/** The content after its bytes are in the bucket: the upload's id is the message's handle. */
export async function uploaded(
  content: MessageContent,
  onProgress: (fraction: number) => void = () => undefined,
): Promise<MessageContent> {
  if (!("pending" in content) || content.uploadId || !content.pending) return content;
  const size = Math.max(1, content.pending.size);
  const uploadId = await uploadAttachment(content.pending, (sent) => onProgress(Math.min(1, sent / size)));
  return { ...content, uploadId };
}
