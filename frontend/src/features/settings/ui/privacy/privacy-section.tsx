import { useTranslations } from "use-intl";

import type { Me } from "@/features/identity/domain/session";

import { SettingsGroup } from "../settings-row";
import { ConsentSetting } from "./consent-setting";
import { ConsentSwitch } from "./consent-switch";
import { YourData } from "./your-data";

/** Settings › Privacy: согласия из identity (`PATCH /v1/me`), cookie аналитики и выгрузка всех данных. */
export function PrivacySection({ me }: { me: Me }) {
  const t = useTranslations("settingsPrivacy");
  return (
    <div className="flex flex-col gap-6">
      <SettingsGroup title={t("data")}>
        <ConsentSwitch me={me} kind="improve_models" title={t("improveModels")} description={t("improveModelsHint")} />
        <ConsentSwitch me={me} kind="share_location" title={t("shareLocation")} description={t("shareLocationHint")} />
      </SettingsGroup>
      <ConsentSetting />
      <YourData />
    </div>
  );
}
