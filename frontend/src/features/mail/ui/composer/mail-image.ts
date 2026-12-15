import { Image } from "@tiptap/extension-image";

/**
 * Картинка в тексте письма: в редакторе — ссылка на файл черновика, а `data-mail-attachment` говорит серверу,
 * какой файл отправить inline-частью с Content-ID вместо ссылки.
 */
export const MailImage = Image.extend({
  addAttributes() {
    return {
      ...this.parent?.(),
      mailAttachment: {
        default: null,
        parseHTML: (element: HTMLElement) => element.getAttribute("data-mail-attachment"),
        renderHTML: (attributes: { mailAttachment?: string | null }) =>
          attributes.mailAttachment ? { "data-mail-attachment": attributes.mailAttachment } : {},
      },
    };
  },
}).configure({ inline: true, allowBase64: false });
