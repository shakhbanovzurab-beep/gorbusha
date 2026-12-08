"use client";

import { useTranslations } from "use-intl";

import { Separator } from "@/components/ui/separator";
import { portalRoleOfPanel } from "@/features/identity/domain/portal-role";
import type { Me } from "@/features/identity/domain/session";
import { usePanel } from "@/lib/panel-context";

import { SettingsGroup, SettingsRow } from "../settings-row";
import { AccountNameField } from "./account-name-field";
import { AvatarEditor } from "./avatar-editor";
import { DeleteAccount } from "./delete-account";
import { Devices } from "./devices";
import { StoreProfileFields } from "./store-profile-fields";
import { SupplierMinOrder } from "./supplier-min-order";
import { TimeZoneField } from "./time-zone-field";

/** Settings › Account: профиль, фото, устройства и удаление — всё из identity (`/v1/me*`). */
export function AccountSection({ me }: { me: Me }) {
  const t = useTranslations("settings");
  const role = portalRoleOfPanel(usePanel());
  const supplier = me.accounts?.find((account) => account.kind === "supplier");
  const canManageMinOrder = supplier?.is_owner === true || supplier?.job_title === "head";

  const timeZone = (
    <SettingsRow title={t("profile.timeZone")} description={t("profile.timeZoneHint")} htmlFor="settings-time-zone">
      <TimeZoneField id="settings-time-zone" me={me} />
    </SettingsRow>
  );

  return (
    <div className="flex flex-col gap-6">
      <AvatarEditor me={me} role={role} />
      <Separator />
      <SettingsGroup>
        {role ? <AccountNameField role={role} /> : null}
        {role === "supplier" && canManageMinOrder ? <SupplierMinOrder role={role} /> : null}
        {role === "store" ? null : timeZone}
      </SettingsGroup>
      {role === "store" ? (
        <SettingsGroup title={t("profile.storeGroup")}>
          <StoreProfileFields scope="store" />
          {timeZone}
        </SettingsGroup>
      ) : null}
      <Devices />
      <DeleteAccount email={me.email} />
    </div>
  );
}
