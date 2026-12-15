"use client";

import { useEffect, useRef } from "react";

import type { Editor } from "@tiptap/core";
import { TextAlign } from "@tiptap/extension-text-align";
import { BackgroundColor, Color, FontFamily, FontSize, TextStyle } from "@tiptap/extension-text-style";
import { Placeholder } from "@tiptap/extensions";
import { EditorContent, useEditor } from "@tiptap/react";
import { StarterKit } from "@tiptap/starter-kit";
import { useTranslations } from "use-intl";

import { useAttachments } from "../../model/use-attachments";
import { EditorToolbar } from "./editor-toolbar";
import { insertPictures } from "./insert-pictures";
import { LeoSelectionMenu } from "./leo-selection-menu";
import { MailImage } from "./mail-image";

/**
 * Визуальный редактор письма: шрифты, размеры, цвета, списки, выравнивание, ссылки, картинки, цитаты, отмена и
 * повтор. Вставка форматированного текста сохраняет форматирование; вставленная картинка становится файлом письма.
 */
export function MailEditor({ initial, onChange }: { initial: string; onChange: (html: string, text: string) => void }) {
  const t = useTranslations("mailCompose.compose");
  const { attach } = useAttachments();
  const editorRef = useRef<Editor | null>(null);
  const editor = useEditor({
    immediatelyRender: false,
    extensions: [
      StarterKit.configure({ link: { openOnClick: false, autolink: true, defaultProtocol: "https" } }),
      TextStyle,
      Color,
      BackgroundColor,
      FontFamily,
      FontSize,
      TextAlign.configure({ types: ["heading", "paragraph"] }),
      MailImage,
      Placeholder.configure({ placeholder: t("body") }),
    ],
    content: initial,
    editorProps: {
      attributes: {
        class: "mail-editor min-h-48 px-3 py-2 text-sm outline-none",
        dir: "auto",
        "aria-label": t("body"),
      },
      handlePaste: (_view, event) => {
        const images = [...(event.clipboardData?.files ?? [])].filter((file) => file.type.startsWith("image/"));
        if (images.length === 0 || !editorRef.current) return false;
        void insertPictures(editorRef.current, images, attach);
        return true;
      },
    },
    onUpdate: ({ editor: current }) => onChange(current.getHTML(), current.getText({ blockSeparator: "\n\n" })),
  });
  useEffect(() => {
    editorRef.current = editor;
  }, [editor]);
  if (!editor) return <div className="min-h-48" />;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <EditorToolbar editor={editor} />
      <div className="min-h-0 flex-1 overflow-y-auto">
        <EditorContent editor={editor} />
      </div>
      <LeoSelectionMenu editor={editor} />
    </div>
  );
}
