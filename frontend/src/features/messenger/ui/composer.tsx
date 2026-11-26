"use client";

import { useEffect, useRef, useState } from "react";

import { toast } from "sonner";

import type { Chat, Message, MessageContent } from "../domain/types";
import { attachmentMessage, recordingContent } from "../model/upload";
import { AttachMenu } from "./attach-menu";
import { ComposerActions } from "./composer-actions";
import { ComposerInput } from "./composer-input";
import { ComposerReply } from "./composer-reply";
import { RecordedBar, RecordingBar } from "./recording-bar";
import { MAX_RECORDING_SECONDS, type RecordingMode, useRecorder } from "./use-recorder";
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
  onSend: (content: MessageContent, options?: { onFailed?: () => void }) => void;
}) {
  const [text, setText] = useState("");
  const caret = useRef(0);
  const [mode, setMode] = useState<RecordingMode>("voice");
  // Готовая запись, ещё не отправленная: лимит остановил её, решает человек.
  const [recorded, setRecorded] = useState<{
    blob: Blob;
    seconds: number;
    mode: RecordingMode;
    levels: number[];
  } | null>(null);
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

  const addFiles = async (files: FileList | null, kind: "image" | "video" | "document") => {
    if (!files?.length) return;
    await Promise.all(
      Array.from(files).map(async (file) => {
        try {
          onSend(await attachmentMessage(file, kind));
        } catch {
          toast.error("Не удалось загрузить файл", { description: file.name });
        }
      }),
    );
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

  const beginRecording = async (next: RecordingMode = mode) => {
    setRecorded(null);
    const result = await recorder.start(next);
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
    // The bubble appears at once; the bytes upload behind it.
    onSend(recordingContent(result.blob, result.seconds, mode));
  };

  // Two minutes is the longest recording, not a reason to send it: it waits for the person.
  const holdRecording = async () => {
    const levels = recorder.levels;
    const result = await recorder.stop();
    if (!result) return;
    setRecorded({ ...result, mode, levels });
  };

  useRecordingLimit(recorder.recording, () => void holdRecording());

  if (recorded) {
    return (
      <div className="border-t bg-background p-3">
        <RecordedBar
          seconds={recorded.seconds}
          levels={recorded.levels}
          atLimit={recorded.seconds >= MAX_RECORDING_SECONDS}
          onDiscard={() => setRecorded(null)}
          onRerecord={() => void beginRecording(recorded.mode)}
          onSend={() => {
            const kept = recorded;
            onSend(recordingContent(kept.blob, kept.seconds, kept.mode), {
              // Не ушло — запись возвращается в поле ввода, а не пропадает.
              onFailed: () => setRecorded(kept),
            });
            setRecorded(null);
          }}
        />
      </div>
    );
  }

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
          <AttachMenu
            locating={locating}
            onFiles={(files, kind) => void addFiles(files, kind)}
            onLocation={sendLocation}
          />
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
