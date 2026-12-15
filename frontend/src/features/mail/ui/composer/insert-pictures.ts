import type { Editor } from "@tiptap/core";

import { composer } from "../../model/composer-store";
import { draftFileLink } from "../../model/mail-commands";
import type { useAttachments } from "../../model/use-attachments";

/** Вставляет картинку файлом письма: загрузка, затем ссылка на неё в тексте. */
export async function insertPictures(
  editor: Editor,
  files: File[],
  attach: ReturnType<typeof useAttachments>["attach"],
) {
  const added = await attach(files, true);
  const draftId = composer.state().draftId;
  if (!draftId) return;
  const links = await Promise.all(added.map((file) => draftFileLink(draftId, file.id)));
  for (const [index, file] of added.entries()) {
    const src = links[index];
    editor
      .chain()
      .focus()
      .insertContent({ type: "image", attrs: { src, alt: file.filename, mailAttachment: file.id } })
      .run();
  }
}
