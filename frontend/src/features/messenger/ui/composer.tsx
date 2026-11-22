"use client";

import { useEffect, useRef, useState } from "react";

import { toast } from "sonner";

import type { Chat, Message, MessageContent } from "../domain/types";
import { AttachMenu } from "./attach-menu";
import { ComposerActions } from "./composer-actions";
import { ComposerInput } from "./composer-input";
import { ComposerReply } from "./composer-reply";
import { RecordingBar } from "./recording-bar";
import { type RecordingMode, useRecorder } from "./use-recorder";
import { useRecordingLimit } from "./use-recording-limit";

/** Text, emoji, attachments, location, voice messages and video notes. */
export function Composer({
  chat,
  replyTo,
  onCancelReply,
  onSend,
}: {
  chat: Chat;
  replyTo?: Message | null;
  onCancelReply?: () => void;
  onSend: (content: MessageContent) => void;
}) {
  const [text, setText] = useState("");
  // Позиция курсора нужна только обработчикам, поэтому храним её в ref без лишних перерисовок.
  const caret = useRef(0);
  const [mode, setMode] = useState<RecordingMode>("voice");
  const [locating, setLocating] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const clickTimer = useRef<number | null>(null);
  const recorder = useRecorder();

  useEffect(() => {
    const element = textareaRef.current;
    if (!element) return;
    element.style.height = "0px";
    element.style.height = `${Math.min(element.scrollHeight, 144)}px`;
  }, [text]);

  useEffect(
    () => () => {
      if (clickTimer.current !== null) window.clearTimeout(clickTimer.current);
    },
    [],
  );

  const sendText = () => {
    const value = text.trim();
    if (!value) return;
    onSend({ kind: "text", text: value });
    setText("");
    caret.current = 0;
    textareaRef.current?.focus();
  };

  const insertEmoji = (emoji: string) => {
    const start = Math.min(caret.current, text.length);
    const next = `${text.slice(0, start)}${emoji}${text.slice(start)}`;
    const cursor = start + emoji.length;
    setText(next);
    caret.current = cursor;
    textareaRef.current?.setSelectionRange(cursor, cursor);
  };

  const addFiles = (files: FileList | null, kind: "image" | "video" | "document") => {
    if (!files?.length) return;
    for (const file of Array.from(files)) {
      const url = URL.createObjectURL(file);
      if (kind === "image") onSend({ kind: "image", url, name: file.name });
      else if (kind === "video") onSend({ kind: "video", url, name: file.name });
      else onSend({ kind: "document", url, name: file.name, size: file.size });
    }
  };

  const sendLocation = () => {
    if (!navigator.geolocation) {
      toast.error("Браузер не поддерживает геолокацию");
      return;
    }
    setLocating(true);
    toast.loading("Определяем геопозицию…", { id: "geo" });
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false);
        toast.success("Геопозиция отправлена", { id: "geo" });
        onSend({
          kind: "location",
          lat: position.coords.latitude,
          lon: position.coords.longitude,
          accuracy: Math.round(position.coords.accuracy),
        });
      },
      () => {
        setLocating(false);
        toast.error("Не удалось определить геопозицию. Разрешите доступ в браузере.", { id: "geo" });
      },
      { enableHighAccuracy: true, timeout: 12_000 },
    );
  };

  const beginRecording = async () => {
    const result = await recorder.start(mode);
    if (!result.ok) toast.error(result.message);
  };

  const onRecordClick = () => {
    if (clickTimer.current !== null) return;
    clickTimer.current = window.setTimeout(() => {
      clickTimer.current = null;
      void beginRecording();
    }, 260);
  };

  const onRecordDoubleClick = () => {
    if (clickTimer.current !== null) {
      window.clearTimeout(clickTimer.current);
      clickTimer.current = null;
    }
    const next = mode === "voice" ? "video" : "voice";
    setMode(next);
  };

  const finishRecording = async () => {
    const result = await recorder.stop();
    if (!result) return;
    const url = URL.createObjectURL(result.blob);
    onSend(
      mode === "voice"
        ? { kind: "audio", url, duration: result.seconds }
        : { kind: "videoNote", url, duration: result.seconds },
    );
  };

  useRecordingLimit(recorder.recording, () => void finishRecording());

  if (recorder.recording) {
    return (
      <div className="border-t bg-background p-3">
        <RecordingBar
          mode={mode}
          seconds={recorder.seconds}
          stream={recorder.stream}
          levels={recorder.levels}
          onCancel={recorder.cancel}
          onSend={() => void finishRecording()}
        />
      </div>
    );
  }

  return (
    <div className="border-t bg-background p-3">
      {replyTo && onCancelReply ? (
        <ComposerReply reply={replyTo} chatName={chat.name} onCancel={onCancelReply} />
      ) : null}
      <div className="flex items-center gap-2">
        <div className="flex min-w-0 flex-1 items-center gap-1 rounded-2xl border bg-background px-1.5 py-1 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20">
          <AttachMenu locating={locating} onFiles={addFiles} onLocation={sendLocation} />
          <ComposerInput
            value={text}
            textareaRef={textareaRef}
            placeholder={`Сообщение для «${chat.name}»`}
            onChange={(value, nextCaret) => {
              setText(value);
              caret.current = nextCaret;
            }}
            onSelect={(nextCaret) => {
              caret.current = nextCaret;
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                event.preventDefault();
                sendText();
              }
            }}
            onPickEmoji={insertEmoji}
          />
        </div>

        <ComposerActions
          hasText={text.trim() !== ""}
          mode={mode}
          onSend={sendText}
          onRecordClick={onRecordClick}
          onRecordDoubleClick={onRecordDoubleClick}
        />
      </div>
    </div>
  );
}
