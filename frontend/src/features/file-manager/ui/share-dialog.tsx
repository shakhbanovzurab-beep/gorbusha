"use client";

import { useState } from "react";

import { Check, Copy, Link2 } from "lucide-react";
import { toast } from "sonner";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiErrorDescription } from "@/lib/api/error-description";
import { copyText } from "@/lib/copy-text";

import type { FileItem, ShareLink } from "../domain/contract";
import { createShareLink } from "../model/share-actions";

/** Makes a public link for one file; a password is optional and checked by the public page. */
export function ShareDialog({ file, onOpenChange }: { file: FileItem | null; onOpenChange: (open: boolean) => void }) {
  const t = useTranslations("fileManager");
  const common = useTranslations("common");
  const [protectedByPassword, setProtectedByPassword] = useState(false);
  const [password, setPassword] = useState("");
  const [link, setLink] = useState<ShareLink | null>(null);
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState(false);

  const close = () => {
    setProtectedByPassword(false);
    setPassword("");
    setLink(null);
    setPending(false);
    setCopied(false);
    onOpenChange(false);
  };

  const create = async () => {
    if (!file) return;
    if (protectedByPassword && password.trim() === "") {
      toast.error(t("shareLink.passwordRequired"));
      return;
    }
    setPending(true);
    try {
      setLink(await createShareLink(file.id, protectedByPassword ? password : null));
    } catch (error) {
      toast.error(t("shareLink.failed"), { description: apiErrorDescription(error) });
    } finally {
      setPending(false);
    }
  };

  const copy = async () => {
    if (!link) return;
    await copyText(link.short_url ?? link.url);
    setCopied(true);
    toast.success(t("shareLink.copied"));
  };

  return (
    <Dialog open={file !== null} onOpenChange={(next) => (next ? undefined : close())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("dialogs.shareTitle", { name: file?.name ?? "" })}</DialogTitle>
          <DialogDescription>{t("shareLink.description")}</DialogDescription>
        </DialogHeader>

        {link ? (
          <div className="flex flex-col gap-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="share-link">{t("shareLink.linkLabel")}</Label>
              <div className="flex items-center gap-2">
                <Input id="share-link" readOnly value={link.short_url ?? link.url} dir="ltr" />
                <Button type="button" size="icon" onClick={() => void copy()} aria-label={common("actions.copyLink")}>
                  {copied ? <Check /> : <Copy />}
                </Button>
              </div>
            </div>
            {link.password_required ? (
              <p className="flex items-center gap-2 text-muted-foreground text-sm">
                <Link2 className="size-4 shrink-0" aria-hidden="true" />
                {t("shareLink.passwordNote")}
              </p>
            ) : null}
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            <div className="flex items-center gap-2 text-sm">
              <Checkbox
                id="share-protect"
                checked={protectedByPassword}
                onCheckedChange={(checked) => setProtectedByPassword(checked === true)}
              />
              <Label htmlFor="share-protect">{t("shareLink.protect")}</Label>
            </div>
            {protectedByPassword ? (
              <div className="grid gap-1.5">
                <Label htmlFor="share-password">{t("shareLink.password")}</Label>
                <Input
                  id="share-password"
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  maxLength={128}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </div>
            ) : null}
          </div>
        )}

        <DialogFooter>
          {link ? (
            <Button type="button" onClick={close}>
              {common("actions.close")}
            </Button>
          ) : (
            <>
              <Button type="button" variant="outline" onClick={close} disabled={pending}>
                {common("actions.cancel")}
              </Button>
              <Button type="button" onClick={() => void create()} disabled={pending || !file}>
                {pending ? t("shareLink.creating") : common("actions.create")}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
