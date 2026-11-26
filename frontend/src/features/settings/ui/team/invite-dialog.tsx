"use client";

import { useState } from "react";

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
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

import { isTeamPermission, JOB_TITLES, type JobTitle, TEAM_PERMISSIONS, type TeamPermission } from "../../domain/team";

interface InviteDialogProps {
  open: boolean;
  busy: boolean;
  /** The default rights of each job title, as the server gives them. */
  positions: { job_title: string; permissions: string[] }[];
  onOpenChange: (open: boolean) => void;
  onInvite: (email: string, position: JobTitle, permissions: TeamPermission[]) => void;
}

/** Inviting a person: their mail, the position, and the rights it carries or the head edits. */
export function InviteDialog({ open, busy, positions, onOpenChange, onInvite }: InviteDialogProps) {
  const t = useTranslations("settingsTeam");
  const common = useTranslations("common");
  const [email, setEmail] = useState("");
  const [position, setPosition] = useState<JobTitle>("sales");
  const valid = email.includes("@");

  const rightsOf = (title: JobTitle) =>
    (positions.find((item) => item.job_title === title)?.permissions ?? []).filter(isTeamPermission);
  const [rights, setRights] = useState<TeamPermission[]>(() => rightsOf("sales"));

  const close = () => {
    setEmail("");
    setPosition("sales");
    setRights(rightsOf("sales"));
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
            <Select
              value={position}
              onValueChange={(value) => {
                const next = value as JobTitle;
                setPosition(next);
                setRights(rightsOf(next));
              }}
            >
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
          <div className="flex flex-col gap-2">
            <span className="font-medium text-sm">{t("access")}</span>
            <div className="grid gap-2">
              {TEAM_PERMISSIONS.map((permission) => (
                <label
                  key={permission}
                  htmlFor={`permission-${permission}`}
                  className="flex items-center gap-2 text-sm"
                >
                  <Checkbox
                    id={`permission-${permission}`}
                    checked={rights.includes(permission)}
                    onCheckedChange={(checked) =>
                      setRights((current) =>
                        checked === true
                          ? [...new Set([...current, permission])]
                          : current.filter((item) => item !== permission),
                      )
                    }
                  />
                  {t(`permissions.${permission}`)}
                </label>
              ))}
            </div>
            <p className="text-muted-foreground text-xs">{t("accessHint")}</p>
          </div>
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" onClick={close}>
            {common("actions.cancel")}
          </Button>
          <Button
            type="button"
            onClick={() =>
              onInvite(
                email.trim(),
                position,
                TEAM_PERMISSIONS.filter((item) => rights.includes(item)),
              )
            }
            disabled={!valid || busy}
          >
            {t("invite")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
