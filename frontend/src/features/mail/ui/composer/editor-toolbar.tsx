"use client";

import type { ReactNode } from "react";

import type { Editor } from "@tiptap/core";
import { useEditorState } from "@tiptap/react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Bold,
  Italic,
  List,
  ListOrdered,
  type LucideIcon,
  Quote,
  Redo2,
  RemoveFormatting,
  Strikethrough,
  Underline,
  Undo2,
} from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Toggle } from "@/components/ui/toggle";

import { FontControls } from "./font-controls";
import { InsertControls } from "./insert-controls";

type MarkKey =
  | "bold"
  | "italic"
  | "underline"
  | "strike"
  | "bullets"
  | "numbers"
  | "quote"
  | "align_left"
  | "align_center"
  | "align_right";
type Mark = { key: MarkKey; icon: LucideIcon; active: (e: Editor) => boolean; run: (e: Editor) => void };

const MARKS: readonly Mark[] = [
  { key: "bold", icon: Bold, active: (e) => e.isActive("bold"), run: (e) => e.chain().focus().toggleBold().run() },
  {
    key: "italic",
    icon: Italic,
    active: (e) => e.isActive("italic"),
    run: (e) => e.chain().focus().toggleItalic().run(),
  },
  {
    key: "underline",
    icon: Underline,
    active: (e) => e.isActive("underline"),
    run: (e) => e.chain().focus().toggleUnderline().run(),
  },
  {
    key: "strike",
    icon: Strikethrough,
    active: (e) => e.isActive("strike"),
    run: (e) => e.chain().focus().toggleStrike().run(),
  },
];
const BLOCKS: readonly Mark[] = [
  {
    key: "bullets",
    icon: List,
    active: (e) => e.isActive("bulletList"),
    run: (e) => e.chain().focus().toggleBulletList().run(),
  },
  {
    key: "numbers",
    icon: ListOrdered,
    active: (e) => e.isActive("orderedList"),
    run: (e) => e.chain().focus().toggleOrderedList().run(),
  },
  {
    key: "quote",
    icon: Quote,
    active: (e) => e.isActive("blockquote"),
    run: (e) => e.chain().focus().toggleBlockquote().run(),
  },
];
const ALIGN_ICONS = { left: AlignLeft, center: AlignCenter, right: AlignRight } as const;
const ALIGN: readonly Mark[] = (["left", "center", "right"] as const).map((side) => ({
  key: `align_${side}` as const,
  icon: ALIGN_ICONS[side],
  active: (e: Editor) => e.isActive({ textAlign: side }),
  run: (e: Editor) => e.chain().focus().setTextAlign(side).run(),
}));

/** Панель форматирования: каждая кнопка показывает, включено ли её оформление у выделения. */
export function EditorToolbar({ editor }: { editor: Editor }) {
  const t = useTranslations("mailCompose.editor");
  const state = useEditorState({
    editor,
    selector: ({ editor: e }) => ({
      active: Object.fromEntries([...MARKS, ...BLOCKS, ...ALIGN].map((mark) => [mark.key, mark.active(e)])),
      undo: e.can().undo(),
      redo: e.can().redo(),
    }),
  });

  const group = (marks: readonly Mark[]) =>
    marks.map((mark) => (
      <Toggle
        key={mark.key}
        size="sm"
        pressed={Boolean(state.active[mark.key])}
        onPressedChange={() => mark.run(editor)}
        aria-label={t(mark.key)}
        title={t(mark.key)}
      >
        <mark.icon />
      </Toggle>
    ));

  return (
    <div role="toolbar" aria-label={t("toolbar")} className="flex flex-wrap items-center gap-0.5 border-b px-1.5 py-1">
      <Divided>
        <Button
          variant="ghost"
          size="icon-sm"
          disabled={!state.undo}
          onClick={() => editor.chain().focus().undo().run()}
          aria-label={t("undo")}
          title={t("undo")}
        >
          <Undo2 />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          disabled={!state.redo}
          onClick={() => editor.chain().focus().redo().run()}
          aria-label={t("redo")}
          title={t("redo")}
        >
          <Redo2 />
        </Button>
      </Divided>
      <Divided>{group(MARKS)}</Divided>
      <Divided>
        <FontControls editor={editor} />
      </Divided>
      <Divided>{group(BLOCKS)}</Divided>
      <Divided>{group(ALIGN)}</Divided>
      <InsertControls editor={editor} />
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => editor.chain().focus().unsetAllMarks().clearNodes().run()}
        aria-label={t("clear")}
        title={t("clear")}
      >
        <RemoveFormatting />
      </Button>
    </div>
  );
}

function Divided({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      <Separator orientation="vertical" className="mx-0.5 h-5 data-vertical:self-center" />
    </>
  );
}
