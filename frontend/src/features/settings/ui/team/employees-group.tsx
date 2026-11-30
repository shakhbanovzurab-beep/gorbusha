"use client";

import { ChevronRight, UserPlus } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getInitials } from "@/lib/utils";

import { type Employee, TEAM_LIMIT } from "../../domain/team";
import { SettingsGroup } from "../settings-row";

/** Settings › Team: the account's active members and the invitation button. */
export function EmployeesGroup({
  employees,
  taken,
  canManage,
  full,
  onInvite,
  onEdit,
}: {
  employees: Employee[];
  taken: number;
  canManage: boolean;
  full: boolean;
  onInvite: () => void;
  onEdit: (employee: Employee) => void;
}) {
  const t = useTranslations("settingsTeam");
  const format = useFormatter();

  return (
    <SettingsGroup title={t("employees")}>
      <div className="flex flex-wrap items-center justify-between gap-3 py-4">
        <p className="text-muted-foreground text-sm">{t("employeesHint")}</p>
        <div className="flex items-center gap-3">
          <span className="text-muted-foreground text-sm tabular-nums">
            {format.number(taken)} / {format.number(TEAM_LIMIT)}
          </span>
          {canManage ? (
            <Button type="button" size="sm" disabled={full} onClick={onInvite}>
              <UserPlus />
              {t("invite")}
            </Button>
          ) : null}
        </div>
      </div>
      <ul className="divide-y">
        {employees.map((employee) => (
          <li key={employee.id}>
            <button
              type="button"
              onClick={() => onEdit(employee)}
              className="flex w-full items-center gap-3 py-3 text-start"
            >
              <Avatar className="size-9">
                <AvatarFallback>{getInitials(employee.name)}</AvatarFallback>
              </Avatar>
              <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex items-center gap-2 truncate font-medium text-sm">
                  {employee.name}
                  {employee.owner ? <Badge variant="secondary">{t("owner")}</Badge> : null}
                  {employee.you ? <Badge variant="outline">{t("you")}</Badge> : null}
                </span>
                <span className="truncate text-muted-foreground text-xs" dir="ltr">
                  {employee.email}
                </span>
              </span>
              <span className="max-w-44 shrink-0 truncate text-muted-foreground text-sm">
                {t(`jobTitles.${employee.position}`)}
              </span>
              <ChevronRight className="size-4 shrink-0 text-muted-foreground rtl:-scale-x-90" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </SettingsGroup>
  );
}
