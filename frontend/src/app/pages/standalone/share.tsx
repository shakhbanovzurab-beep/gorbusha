"use client";

import { type ReactNode, useEffect, useState } from "react";

import { Download, FileText, LockKeyhole } from "lucide-react";
import { useLocale, useTranslations } from "use-intl";

import { PageMeta } from "@/app/root/page-meta";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { filesApi } from "@/features/file-manager/api/files-api";
import type { PublicShare } from "@/features/file-manager/domain/contract";
import { formatBytes } from "@/i18n/format-units";
import { ApiError } from "@/lib/api/errors";
import { useParams } from "@/lib/navigation";
import { saveFile } from "@/lib/save-file";

type ShareHome = "ru" | "eu";
type DownloadResult = "saved" | "wrong_password" | "failed";

// Скачивание вынесено из компонента: try/catch с await внутри компонента React Compiler не оптимизирует.
async function downloadShare(home: ShareHome, token: string, card: PublicShare, password: string) {
  try {
    const link = await filesApi.downloadShare(home, token, card.password_required ? password : null);
    saveFile(link.url, card.name);
    return "saved" satisfies DownloadResult;
  } catch (error) {
    if (error instanceof ApiError && error.code === "share_password_invalid") return "wrong_password";
    return "failed";
  }
}

/** The public page behind a share link; it never needs a cabinet session. */
export function Component() {
  const t = useTranslations("fileManager");
  const { home = "", token = "" } = useParams<{ home: string; token: string }>();
  const shareHome: ShareHome | null = home === "ru" || home === "eu" ? home : null;
  const [card, setCard] = useState<PublicShare | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    // Неизвестный дом в адресе отрисовывается как недействительная ссылка без запроса.
    if (shareHome === null) return;
    let live = true;
    filesApi
      .publicShare(shareHome, token)
      .then((next) => {
        if (live) setCard(next);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, [shareHome, token]);

  let body: ReactNode = <ShareUnavailable />;
  if (!failed && shareHome !== null) {
    body =
      card === null ? (
        <p className="text-center text-muted-foreground text-sm">{t("loading")}</p>
      ) : (
        <ShareCard card={card} home={shareHome} token={token} onFailed={() => setFailed(true)} />
      );
  }

  return (
    <>
      <PageMeta title={t("publicShare.metaTitle")} />
      <main className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 py-12">
        <div className="w-full max-w-md rounded-2xl border bg-card p-6 shadow-sm">{body}</div>
      </main>
    </>
  );
}

function ShareUnavailable() {
  const t = useTranslations("fileManager");
  return (
    <div className="text-center">
      <LockKeyhole className="mx-auto size-10 text-muted-foreground" aria-hidden="true" />
      <h1 className="mt-4 font-semibold text-lg">{t("publicShare.invalid")}</h1>
      <p className="mt-2 text-muted-foreground text-sm">{t("publicShare.invalidDescription")}</p>
    </div>
  );
}

interface ShareCardProps {
  card: PublicShare;
  home: ShareHome;
  token: string;
  onFailed: () => void;
}

function ShareCard({ card, home, token, onFailed }: ShareCardProps) {
  const t = useTranslations("fileManager");
  const locale = useLocale();
  const [password, setPassword] = useState("");
  const [wrongPassword, setWrongPassword] = useState(false);
  const [pending, setPending] = useState(false);

  const download = () => {
    setPending(true);
    setWrongPassword(false);
    void downloadShare(home, token, card, password).then((result) => {
      setPending(false);
      if (result === "wrong_password") setWrongPassword(true);
      if (result === "failed") onFailed();
    });
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex items-center gap-3">
        <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-muted">
          <FileText className="size-5 text-muted-foreground" aria-hidden="true" />
        </span>
        <div className="min-w-0">
          <h1 className="truncate font-semibold text-lg" dir="auto">
            {card.name}
          </h1>
          <p className="text-muted-foreground text-sm">
            {formatBytes(locale, card.size_bytes)}
            {card.password_required ? ` · ${t("publicShare.protected")}` : null}
          </p>
        </div>
      </div>

      {card.password_required ? (
        <div className="grid gap-1.5">
          <Label htmlFor="share-password">{t("shareLink.password")}</Label>
          <Input
            id="share-password"
            type="password"
            value={password}
            autoComplete="current-password"
            onChange={(event) => {
              setPassword(event.target.value);
              setWrongPassword(false);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter") download();
            }}
          />
          {wrongPassword ? <p className="text-destructive text-sm">{t("publicShare.wrongPassword")}</p> : null}
        </div>
      ) : null}

      <Button type="button" onClick={download} disabled={pending}>
        <Download />
        {pending ? t("publicShare.opening") : t("menu.download")}
      </Button>
    </div>
  );
}
