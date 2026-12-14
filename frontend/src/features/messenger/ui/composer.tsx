"use client";

import { useEffect, useRef, useState } from "react";

import { toast } from "sonner";

import type { Chat, Message, MessageContent } from "../domain/types";
import { useMessengerStore } from "../model/store";
import { fileContent, recordingContent } from "../model/upload";
import { recordingWaveform } from "../model/waveform";
import { AttachMenu } from "./attach-menu";
import { ComposerActions } from "./composer-actions";
import { ComposerInput } from "./composer-input";
import { RecordedComposer, type RecordedTake, RecordingComposer } from "./composer-recording";
import { ComposerReply } from "./composer-reply";
import { useComposerDraft } from "./use-composer-draft";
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
  onSend: (content: MessageContent, options?: { onFailed?: () => void }) => void;
}) {
  const [mode, setMode] = useState<RecordingMode>("voice");
  // Готовая запись, ещё не отправленная: лимит остановил её, решает человек.
  const [recorded, setRecorded] = useState<RecordedTake | null>(null);
  const [locating, setLocating] = useState(false);
  const clickTimer = useRef<number | null>(null);
  const recorder = useRecorder();
  const typing = useMessengerStore((state) => state.typing);
  const { text, textareaRef, sendText, insertEmoji, changeText, setCaret } = useComposerDraft(onSend);

  useEffect(
    () => () => {
      if (clickTimer.current !== null) window.clearTimeout(clickTimer.current);
    },
    [],
  );

  // Каждый файл виден сразу: пузырь с превью и прогрессом, байты уходят следом.
  const addFiles = (files: FileList | null, kind: "image" | "video" | "document") => {
    for (const file of Array.from(files ?? [])) onSend(fileContent(file, kind));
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
    if (result.blob.size === 0) {
      toast.error("Запись не получилась: микрофон не передал звук");
      return;
    }
    // The bubble appears at once; the bytes upload behind it.
    const waveform = mode === "voice" ? await recordingWaveform(result.blob) : null;
    onSend(recordingContent(result.blob, result.seconds, mode, waveform));
  };

  // Two minutes is the longest recording, not a reason to send it: it waits for the person.
  const holdRecording = async () => {
    const levels = recorder.levels;
    const result = await recorder.stop();
    if (!result || result.blob.size === 0) return;
    setRecorded({ ...result, mode, levels });
  };

  useRecordingLimit(recorder.recording, () => void holdRecording());

  const sendRecorded = async (kept: RecordedTake) => {
    const waveform = kept.mode === "voice" ? await recordingWaveform(kept.blob) : null;
    onSend(recordingContent(kept.blob, kept.seconds, kept.mode, waveform), {
      // Не ушло — запись возвращается в поле ввода, а не пропадает.
      onFailed: () => setRecorded(kept),
    });
    setRecorded(null);
  };

  if (recorded) {
    return (
      <RecordedComposer
        recorded={recorded}
        onDiscard={() => setRecorded(null)}
        onRerecord={() => void beginRecording(recorded.mode)}
        onSend={() => void sendRecorded(recorded)}
      />
    );
  }

  if (recorder.recording) {
    return (
      <RecordingComposer
        mode={mode}
        seconds={recorder.seconds}
        stream={recorder.stream}
        levels={recorder.levels}
        onCancel={recorder.cancel}
        onSend={() => void finishRecording()}
      />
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
            onChange={(value, caret) => {
              changeText(value, caret);
              if (value.trim()) typing(chat.id);
            }}
            onSelect={setCaret}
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
