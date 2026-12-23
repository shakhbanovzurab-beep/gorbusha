"use client";

import { useTranslations } from "use-intl";

import { usePanel } from "@/lib/panel-context";

import { MODULES, type ModuleKey, type ModulePanel } from "../domain/modules";
import { setModuleEnabled, useModules } from "../model/modules-store";
import { OnDemandSwitch } from "./on-demand-switch";
import { SettingSwitch } from "./setting-switch";
import { SettingsGroup } from "./settings-row";

const MODULE_LABEL_KEYS = {
  meetings: "tools.modules.meetings",
  mail: "tools.modules.mail",
  calendar: "tools.modules.calendar",
  kanban: "tools.modules.kanban",
  whiteboards: "tools.modules.whiteboards",
  files: "tools.modules.files",
} as const satisfies Record<ModuleKey, string>;

const MODULE_DESCRIPTION_KEYS = {
  meetings: "tools.moduleDescriptions.meetings",
  mail: "tools.moduleDescriptions.mail",
  calendar: "tools.moduleDescriptions.calendar",
  kanban: "tools.moduleDescriptions.kanban",
  whiteboards: "tools.moduleDescriptions.whiteboards",
  files: "tools.moduleDescriptions.files",
} as const satisfies Record<ModuleKey, string>;

/** Settings › Tools: which work tools the panel shows and lets the person open. */
export function ToolsSection() {
  const t = useTranslations("settings");
  const panel = usePanel();
  const modulePanel: ModulePanel = panel === "store" ? "store" : "dashboard";
  const modules = useModules(modulePanel);

  return (
    <SettingsGroup title={t("tools.title")}>
      {MODULES.map((key) => (
        <SettingSwitch
          key={key}
          id={`module-${key}`}
          checked={modules[key]}
          onCheckedChange={(enabled) => setModuleEnabled(modulePanel, key, enabled)}
          title={t(MODULE_LABEL_KEYS[key])}
          description={t(MODULE_DESCRIPTION_KEYS[key])}
        />
      ))}
      {modulePanel === "store" ? <OnDemandSwitch /> : null}
    </SettingsGroup>
  );
}
