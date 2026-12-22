import type { CreateMessageBody } from "../api/messaging-api";
import type { MessageContent } from "../domain/types";
import type { SendOptions } from "./state";

const captionBody = (content: { caption?: string }) => (content.caption ? { caption: content.caption } : {});

/** The API request of a send; null when a file has not finished uploading. */
export function requestOf(
  content: MessageContent,
  clientId: string,
  options: SendOptions = {},
): CreateMessageBody | null {
  if (content.kind === "call") return null;
  const common = {
    client_id: clientId,
    reply_to: options.replyTo ?? null,
    forwarded_from: options.forwardedFrom ?? null,
  };
  if (content.kind === "text") return { ...common, kind: "text", body: { text: content.text } };
  if (content.kind === "location") {
    return {
      ...common,
      kind: "location",
      body: { lat: content.lat, lon: content.lon, accuracy: content.accuracy },
    };
  }
  if (!content.uploadId) return null;
  const attachment = { upload_id: content.uploadId };
  if (content.kind === "audio") {
    const body = content.waveform
      ? { duration: content.duration, waveform: content.waveform }
      : { duration: content.duration };
    return { ...common, kind: "audio", body, attachments: [attachment] };
  }
  if (content.kind === "videoNote") {
    return {
      ...common,
      kind: "video_note",
      body: { duration: content.duration },
      attachments: [attachment],
    };
  }
  if (content.kind === "image") {
    return { ...common, kind: "image", body: captionBody(content), attachments: [attachment] };
  }
  if (content.kind === "video") {
    return { ...common, kind: "video", body: captionBody(content), attachments: [attachment] };
  }
  return { ...common, kind: "document", body: captionBody(content), attachments: [attachment] };
}
