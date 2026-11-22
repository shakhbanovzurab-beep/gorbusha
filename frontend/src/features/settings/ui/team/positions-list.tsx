import { useTranslations } from "use-intl";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { getInitials } from "@/lib/utils";

import { type Employee, JOB_TITLES } from "../../domain/team";
import { SettingsGroup } from "../settings-row";

/** "Positions": the jobs in the team, each with the people who hold it. */
export function PositionsList({ employees }: { employees: Employee[] }) {
  const t = useTranslations("settingsTeam");

  return (
    <SettingsGroup title={t("positions")}>
      <p className="py-4 text-muted-foreground text-sm">{t("positionsHint")}</p>
      <ul className="divide-y">
        {JOB_TITLES.map((title) => {
          const people = employees.filter((employee) => employee.position === title);
          return (
            <li key={title} className="flex items-start justify-between gap-4 py-3">
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="font-medium text-sm">{t(`jobTitles.${title}`)}</span>
                <span className="text-muted-foreground text-sm">{t(`jobTitles.${title}Hint`)}</span>
              </div>
              <div className="flex shrink-0 items-center gap-1.5">
                {people.map((person) => (
                  <Avatar key={person.id} className="size-6" title={person.name}>
                    <AvatarFallback className="text-[10px]">{getInitials(person.name)}</AvatarFallback>
                  </Avatar>
                ))}
              </div>
            </li>
          );
        })}
      </ul>
    </SettingsGroup>
  );
}
