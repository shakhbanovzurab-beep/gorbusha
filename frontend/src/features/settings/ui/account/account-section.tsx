"use client";

import { useTranslations } from "use-intl";

import { Separator } from "@/components/ui/separator";
import { portalRoleOfPanel } from "@/features/identity/domain/portal-role";
import type { Me } from "@/features/identity/domain/session";
import { usePanel } from "@/lib/panel-context";

import { SettingsGroup, SettingsRow } from "../settings-row";
import { AutosaveInput } from "./autosave-input";
import { AvatarEditor } from "./avatar-editor";
import { DeleteAccount } from "./delete-account";
import { Devices } from "./devices";
import { SupplierMinOrder } from "./supplier-min-order";
import { TimeZoneField } from "./time-zone-field";

/** Settings › Account: профиль, фото, устройства и удаление — всё из identity (`/v1/me*`). */
export function AccountSection({ me }: { me: Me }) {
  const t = useTranslations("settings");
  const role = portalRoleOfPanel(usePanel());
  const supplier = me.accounts?.find((account) => account.kind === "supplier");
  const canManageMinOrder = supplier?.is_owner === true || supplier?.job_title === "head";

  return (
    <div className="flex flex-col gap-6">
      <AvatarEditor me={me} role={role} />
      <Separator />
      <SettingsGroup>
        <SettingsRow title={t("profile.fullName")} htmlFor="settings-full-name">
          <AutosaveInput id="settings-full-name" field="full_name" initialValue={me.full_name} />
        </SettingsRow>
        {role === "supplier" && canManageMinOrder ? <SupplierMinOrder role={role} /> : null}
        <SettingsRow
          title={t("profile.displayName")}
          description={t("profile.displayNameHint")}
          htmlFor="settings-display-name"
        >
          <AutosaveInput id="settings-display-name" field="display_name" initialValue={me.display_name ?? ""} />
        </SettingsRow>
        <SettingsRow title={t("profile.timeZone")} description={t("profile.timeZoneHint")} htmlFor="settings-time-zone">
          <TimeZoneField id="settings-time-zone" me={me} />
        </SettingsRow>
      </SettingsGroup>
      <Devices />
      <DeleteAccount email={me.email} />
    </div>
  );
}
