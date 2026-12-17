"use client";

import { useEffect, useRef, useState } from "react";

import { ImageOff } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { useDarkTheme } from "@/hooks/use-dark-theme";

import { frameDocument, textDocumentHtml } from "../../domain/html-frame";
import type { MailDetail } from "../../domain/types";

const MIN_HEIGHT = 60;

/**
 * Текст письма в песочнице. `sandbox` без `allow-scripts`: ни одна строчка письма не выполняется, а без скриптов
 * `allow-same-origin` лишь даёт кабинету измерить высоту. Внешние картинки грузятся, только когда человек разрешил.
 */
export function MailFrame({ message }: { message: MailDetail }) {
  const t = useTranslations("mail.reader");
  const frame = useRef<HTMLIFrameElement>(null);
  const [height, setHeight] = useState(MIN_HEIGHT);
  const [images, setImages] = useState(false);
  const darkTheme = useDarkTheme();
  const source = message.html ?? textDocumentHtml(message.body_text);
  // HTML-письмо свёрстано под белый фон: в тёмной теме оно лежит на белом листе, текстовое следует теме.
  const isHtml = message.html !== null;
  const srcDoc = frameDocument(source, {
    remoteImages: images,
    quoteLabel: t("quote"),
    dark: darkTheme && !isHtml,
    paper: darkTheme && isHtml,
    inlineOrigins: message.inline_origins,
  });

  const [body, setBody] = useState<HTMLElement | null>(null);

  // Картинки, свёрнутые цитаты и шрифты меняют высоту после загрузки: рамка растёт вместе с письмом.
  useEffect(() => {
    if (!body) return;
    const resize = () => setHeight(Math.max(MIN_HEIGHT, body.scrollHeight + 8));
    // ResizeObserver сообщает размер сразу при подписке, затем — при каждом изменении.
    const observer = new ResizeObserver(resize);
    observer.observe(body);
    const pictures = [...body.querySelectorAll("img")];
    for (const picture of pictures) picture.addEventListener("load", resize);
    return () => {
      observer.disconnect();
      for (const picture of pictures) picture.removeEventListener("load", resize);
    };
  }, [body]);

  return (
    <div className="flex flex-col gap-2">
      {message.remote_images > 0 && !images ? (
        <div className="flex flex-wrap items-center gap-2 rounded-lg bg-muted px-3 py-2 text-muted-foreground text-xs">
          <ImageOff className="size-4 shrink-0" aria-hidden />
          <span className="flex-1">{t("imagesBlocked", { count: message.remote_images })}</span>
          <Button size="xs" variant="outline" onClick={() => setImages(true)}>
            {t("showImages")}
          </Button>
        </div>
      ) : null}
      <iframe
        ref={frame}
        title={t("body", { subject: message.subject })}
        srcDoc={srcDoc}
        sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox"
        referrerPolicy="no-referrer"
        onLoad={() => setBody(frame.current?.contentDocument?.body ?? null)}
        className="w-full rounded-md bg-transparent"
        style={{ height }}
      />
    </div>
  );
}
