"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Badge } from "@/components/ui/badge";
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

import { type Employee, JOB_TITLES, type JobTitle } from "../../domain/team";

interface EmployeeDialogProps {
  employee: Employee;
  canManage: boolean;
  canTransfer: boolean;
  busy: boolean;
  onClose: () => void;
  onSave: (jobTitle: JobTitle) => void;
  onRemove: () => void;
  onTransfer: () => void;
}

/** One person's profile: the name and mail come from their own profile; the position sets the rights. */
export function EmployeeDialog({
  employee,
  canManage,
  canTransfer,
  busy,
  onClose,
  onSave,
  onRemove,
  onTransfer,
}: EmployeeDialogProps) {
  const t = useTranslations("settingsTeam");
  const common = useTranslations("common");
  const [position, setPosition] = useState<JobTitle>(employee.position);

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("profileTitle")}</DialogTitle>
          <DialogDescription className="sr-only" dir="ltr">
            {employee.email}
          </DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-2">
            <span className="font-medium">{employee.name}</span>
            {employee.owner ? <Badge variant="secondary">{t("owner")}</Badge> : null}
            {employee.you ? <Badge variant="outline">{t("you")}</Badge> : null}
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="team-employee-email">{t("email")}</Label>
            <Input id="team-employee-email" type="email" dir="ltr" value={employee.email} readOnly />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="team-employee-position">{t("position")}</Label>
            <Select
              value={position}
              disabled={!canManage || employee.you}
              onValueChange={(value) => setPosition(value as JobTitle)}
            >
              <SelectTrigger id="team-employee-position" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {JOB_TITLES.map((title) => (
                    <SelectItem key={title} value={title}>
                      {t(`jobTitles.${title}`)}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <p className="text-muted-foreground text-xs">{t("profileHint")}</p>
        </div>
        <DialogFooter className="gap-2 sm:justify-between">
          <div className="flex flex-wrap gap-2">
            {canManage && !employee.you && !employee.owner ? (
              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button type="button" variant="ghost" size="sm" disabled={busy}>
                    {t("remove")}
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>{t("removeTitle")}</AlertDialogTitle>
                    <AlertDialogDescription>{t("removeHint", { name: employee.name })}</AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>{common("actions.cancel")}</AlertDialogCancel>
                    <AlertDialogAction onClick={onRemove}>{t("remove")}</AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            ) : null}
            {canTransfer && !employee.you && !employee.owner ? (
              <AlertDialog>
                <AlertDialogTrigger asChild>
                  <Button type="button" variant="ghost" size="sm" disabled={busy}>
                    {t("transfer")}
                  </Button>
                </AlertDialogTrigger>
                <AlertDialogContent>
                  <AlertDialogHeader>
                    <AlertDialogTitle>{t("transferTitle")}</AlertDialogTitle>
                    <AlertDialogDescription>{t("transferHint", { name: employee.name })}</AlertDialogDescription>
                  </AlertDialogHeader>
                  <AlertDialogFooter>
                    <AlertDialogCancel>{common("actions.cancel")}</AlertDialogCancel>
                    <AlertDialogAction onClick={onTransfer}>{t("transfer")}</AlertDialogAction>
                  </AlertDialogFooter>
                </AlertDialogContent>
              </AlertDialog>
            ) : null}
          </div>
          <div className="flex gap-2">
            <Button type="button" variant="outline" onClick={onClose}>
              {common("actions.cancel")}
            </Button>
            <Button type="button" onClick={() => onSave(position)} disabled={busy || !canManage || employee.you}>
              {common("actions.save")}
            </Button>
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
