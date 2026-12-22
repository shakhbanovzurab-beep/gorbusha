import { type ReactNode, useState } from "react";

import type { Chat, Message, MessageContent } from "../domain/types";
import type { RecordingMode, Take } from "../model/recorder";
import { useMessengerStore } from "../model/store";
import { fileContent, recordingContent } from "../model/upload";
import { recordingWaveform } from "../model/waveform";
import { AttachMenu } from "./attach-menu";
import { RecordButton, SendButton } from "./composer-actions";
import { EditStrip, ReplyStrip } from "./composer-context";
import { ComposerInput } from "./composer-input";
import { EmojiPicker } from "./emoji-picker";
import { PendingFiles } from "./pending-files";
import { RecordingBar } from "./recording-bar";
import { RecordingReview } from "./recording-review";
import { sendLocation } from "./send-location";
import { useComposerDraft } from "./use-composer-draft";
import { useHoldToRecord } from "./use-hold-to-record";
import type { usePendingFiles } from "./use-pending-files";
import { useRecorder } from "./use-recorder";

const CAPTION_MAX = 1_000;
const TEXT_MAX = 10_000;

/** Черновик нужен один раз, при открытии: дальше поле ведёт его само. */
const draftOf = (chatId: string) => useMessengerStore.getState().drafts[chatId] ?? "";

export interface ComposerProps {
  chat: Chat;
  replyTo: Message | null;
  editing: Extract<Message, { kind: "text" }> | null;
  files: ReturnType<typeof usePendingFiles>;
  /** Отменить ответ или изменение. */
  onCancel: () => void;
  onSend: (content: MessageContent) => void;
  onSaveEdit: (text: string) => void;
  onEditLast: () => void;
}

/** Text, emoji, files with a caption, location, voice messages and video notes. */
export function Composer({ chat, replyTo, editing, files, onCancel, onSend, onSaveEdit, onEditLast }: ComposerProps) {
  const [mode, setMode] = useState<RecordingMode>("voice");
  const [locating, setLocating] = useState(false);
  const typing = useMessengerStore((state) => state.typing);
  const setDraft = useMessengerStore((state) => state.setDraft);
  const { text, setText, field, insertEmoji } = useComposerDraft(
    () => (editing ? editing.text : draftOf(chat.id)),
    editing ? null : (value) => setDraft(chat.id, value),
  );

  const sendTake = async (take: Take, known?: number[] | null) => {
    const waveform = take.mode === "voice" ? (known ?? (await recordingWaveform(take.blob))) : null;
    onSend(recordingContent(take.blob, take.seconds, take.mode, waveform));
  };
  const recorder = useRecorder((take) => void sendTake(take));
  const hold = useHoldToRecord(recorder, mode, () => setMode(mode === "voice" ? "video" : "voice"));
  const { state } = recorder;

  const submit = () => {
    const value = text.trim();
    if (editing) {
      if (value) onSaveEdit(value);
      return;
    }
    // Подпись стоит под первым файлом; слишком длинная уходит следом отдельным сообщением.
    const caption = value.length <= CAPTION_MAX ? value : "";
    files.files.forEach(({ file, kind }, index) => {
      onSend(fileContent(file, kind, (index === 0 && caption) || undefined));
    });
    if (value && (files.files.length === 0 || caption === "")) onSend({ kind: "text", text: value });
    files.clear();
    setText("");
    field.current?.focus();
  };

  const keyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    } else if (event.key === "Escape" && (editing || replyTo)) onCancel();
    else if (event.key === "ArrowUp" && text === "" && !editing) {
      event.preventDefault();
      onEditLast();
    }
  };

  if (state.phase === "review") {
    return (
      <Shell>
        <RecordingReview
          take={state.take}
          url={state.url}
          onDiscard={recorder.cancel}
          onSend={(waveform) => {
            void sendTake(state.take, waveform);
            recorder.cancel();
          }}
        />
      </Shell>
    );
  }

  const live = state.phase === "live";
  const ready = editing !== null || text.trim() !== "" || files.files.length > 0;
  return (
    <Shell>
      <div className="min-w-0 flex-1">
        {editing ? <EditStrip message={editing} onCancel={onCancel} /> : null}
        {replyTo ? <ReplyStrip reply={replyTo} chatName={chat.name} onCancel={onCancel} /> : null}
        <PendingFiles files={files.files} onRemove={files.remove} />
        {live ? (
          <RecordingBar recorder={recorder} live={state} toCancel={hold.toCancel} />
        ) : (
          <div className="flex items-end gap-1 rounded-3xl border bg-background px-1.5 py-1 focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/20">
            {editing ? null : (
              <AttachMenu
                locating={locating}
                onFiles={files.add}
                onVideoNote={() => void recorder.start("video", true)}
                onLocation={() => {
                  setLocating(true);
                  void sendLocation(onSend).finally(() => setLocating(false));
                }}
              />
            )}
            <ComposerInput
              ref={field}
              value={text}
              maxLength={TEXT_MAX}
              placeholder={files.files.length > 0 ? "Подпись…" : "Сообщение…"}
              onChange={(event) => {
                setText(event.target.value);
                if (event.target.value.trim() && !editing) typing(chat.id);
              }}
              onKeyDown={keyDown}
            />
            <EmojiPicker onPick={insertEmoji} />
          </div>
        )}
      </div>
      {/* Кнопка записи остаётся на месте, пока её держат: иначе браузер оборвал бы жест. */}
      {live && state.locked ? null : ready && !live ? (
        <SendButton editing={editing !== null} onSend={submit} />
      ) : (
        <RecordButton mode={mode} handlers={hold.handlers} />
      )}
    </Shell>
  );
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-end gap-1 border-t bg-background p-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] sm:p-3">
      {children}
    </div>
  );
}
