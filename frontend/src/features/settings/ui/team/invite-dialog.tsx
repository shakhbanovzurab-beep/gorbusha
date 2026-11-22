"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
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
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { JOB_TITLES, type JobTitle } from "../../domain/team";

interface InviteDialogProps {
  open: boolean;
  busy: boolean;
  onOpenChange: (open: boolean) => void;
  onInvite: (email: string, position: JobTitle) => void;
}

/** Inviting a person: their mail, then the position that carries their access rights. */
export function InviteDialog({ open, busy, onOpenChange, onInvite }: InviteDialogProps) {
  const t = useTranslations("settingsTeam");
  const common = useTranslations("common");
  const [email, setEmail] = useState("");
  const [position, setPosition] = useState<JobTitle>("buyer");
  const valid = email.includes("@");

  const close = () => {
    setEmail("");
    setPosition("buyer");
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? onOpenChange(true) : close())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("inviteTitle")}</DialogTitle>
          <DialogDescription>{t("inviteHint")}</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="team-invite-email">{t("email")}</Label>
            <Input
              id="team-invite-email"
              type="email"
              dir="ltr"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="team-invite-position">{t("position")}</Label>
            <Select value={position} onValueChange={(value) => setPosition(value as JobTitle)}>
              <SelectTrigger id="team-invite-position" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {JOB_TITLES.map((job) => (
                    <SelectItem key={job} value={job}>
                      {t(`jobTitles.${job}`)}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={close}>
            {common("actions.cancel")}
          </Button>
          <Button type="button" onClick={() => onInvite(email.trim(), position)} disabled={!valid || busy}>
            {t("invite")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
