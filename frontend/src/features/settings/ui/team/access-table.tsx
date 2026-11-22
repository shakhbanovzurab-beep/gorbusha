import { Check, Minus } from "lucide-react";
import { useTranslations } from "use-intl";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { JOB_TITLES, type PositionAccess, TEAM_PERMISSIONS } from "../../domain/team";
import { SettingsGroup } from "../settings-row";

/** "Access rights": which position may use which section, from the server's position matrix. */
export function AccessTable({ positions }: { positions: PositionAccess[] }) {
  const t = useTranslations("settingsTeam");
  const matrix = new Map(positions.map((position) => [position.job_title, new Set(position.permissions)]));

  return (
    <SettingsGroup title={t("access")}>
      <p className="py-4 text-muted-foreground text-sm">{t("accessHint")}</p>
      <div className="overflow-x-auto pb-4">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="h-8 px-2 text-xs">{t("permissionColumn")}</TableHead>
              {TEAM_PERMISSIONS.map((permission) => (
                <TableHead key={permission} className="h-8 px-2 text-center text-xs">
                  {t(`permissions.${permission}`)}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {JOB_TITLES.map((position) => (
              <TableRow key={position}>
                <TableCell className="px-2 py-2 text-sm">{t(`jobTitles.${position}`)}</TableCell>
                {TEAM_PERMISSIONS.map((permission) => {
                  const allowed = matrix.get(position)?.has(permission) ?? false;
                  return (
                    <TableCell key={permission} className="px-2 py-2 text-center">
                      <span className="inline-flex items-center justify-center">
                        {allowed ? (
                          <Check className="size-4 text-foreground" aria-hidden="true" />
                        ) : (
                          <Minus className="size-4 text-muted-foreground" aria-hidden="true" />
                        )}
                        <span className="sr-only">{allowed ? t("allowed") : t("denied")}</span>
                      </span>
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </SettingsGroup>
  );
}
