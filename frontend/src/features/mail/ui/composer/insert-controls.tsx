"use client";

import { type FormEvent, useRef, useState } from "react";

import type { Editor } from "@tiptap/core";
import { ImagePlus, Link2, Smile } from "lucide-react";
import { useTranslations } from "use-intl";

import { EmojiButton } from "@/components/emoji/emoji-button";
import { Button } from "@/components/ui/button";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { useAttachments } from "../../model/use-attachments";
import { insertPictures } from "./insert-pictures";

/** Адрес без схемы получает https: «acme.com» ведёт на сайт, а не на относительный путь. */
const withScheme = (url: string) => (/^[a-z][a-z\d+.-]*:/i.test(url) ? url : `https://${url}`);

/** Ссылка, картинка в тексте и эмодзи. */
export function InsertControls({ editor }: { editor: Editor }) {
  const t = useTranslations("mailCompose.editor");
  const { attach } = useAttachments();
  const picker = useRef<HTMLInputElement>(null);
  const [linking, setLinking] = useState(false);

  const link = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const url = String(new FormData(event.currentTarget).get("url") ?? "").trim();
    const chain = editor.chain().focus().extendMarkRange("link");
    if (url) chain.setLink({ href: withScheme(url) }).run();
    else chain.unsetLink().run();
    setLinking(false);
  };

  return (
    <>
      <Popover open={linking} onOpenChange={setLinking}>
        <PopoverTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={t("link")} title={t("link")}>
            <Link2 />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="start" className="w-80 max-w-[calc(100vw-2rem)] p-1">
          <form onSubmit={link} noValidate>
            <InputGroup>
              <InputGroupInput
                name="url"
                inputMode="url"
                autoFocus
                defaultValue={editor.getAttributes("link").href ?? ""}
                placeholder="https://"
                aria-label={t("linkAddress")}
                autoComplete="off"
                spellCheck={false}
              />
              <InputGroupAddon align="inline-end">
                <InputGroupButton type="submit">{t("linkApply")}</InputGroupButton>
              </InputGroupAddon>
            </InputGroup>
          </form>
        </PopoverContent>
      </Popover>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={() => picker.current?.click()}
        aria-label={t("image")}
        title={t("image")}
      >
        <ImagePlus />
      </Button>
      <input
        ref={picker}
        type="file"
        accept="image/png,image/jpeg,image/gif,image/webp"
        multiple
        hidden
        onChange={(event) => {
          const files = [...(event.currentTarget.files ?? [])];
          event.currentTarget.value = "";
          void insertPictures(editor, files, attach);
        }}
      />
      <EmojiButton onSelect={(emoji) => editor.chain().focus().insertContent(emoji).run()}>
        <Button variant="ghost" size="icon-sm" aria-label={t("emoji")} title={t("emoji")}>
          <Smile />
        </Button>
      </EmojiButton>
    </>
  );
}
