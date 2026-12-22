import type { MediaItem, Message } from "../domain/types";
import { CallMessage } from "./call-message";
import { LocationCard } from "./location-card";
import { DocumentMessage, PictureMessage } from "./message-file";
import { TextMessage } from "./message-text";
import { VideoNoteMessage, VoiceMessage } from "./recording-message";

/** Тело сообщения по его виду: текст, фото, видео, файл, голос, видеосообщение, геопозиция или звонок. */
export function MessageContent({
  message,
  mine,
  onOpenMedia,
  onCallBack,
}: {
  message: Message;
  mine: boolean;
  onOpenMedia: (item: MediaItem) => void;
  onCallBack: (media: "audio" | "video") => void;
}) {
  switch (message.kind) {
    case "text":
      return <TextMessage text={message.text} />;
    case "image":
    case "video":
      return <PictureMessage message={message} onOpenMedia={onOpenMedia} />;
    case "audio":
      return <VoiceMessage message={message} mine={mine} />;
    case "videoNote":
      return <VideoNoteMessage message={message} mine={mine} />;
    case "document":
      return <DocumentMessage message={message} onDark={!mine} />;
    case "location":
      return <LocationCard lat={message.lat} lon={message.lon} accuracy={message.accuracy} />;
    case "call":
      return <CallMessage message={message} onDark={!mine} onCallBack={onCallBack} />;
  }
}
