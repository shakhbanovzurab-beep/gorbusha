"use client";

import { useEffect, useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { useAccount, useAccountActions } from "../../model/account";
import { SettingsRow } from "../settings-row";

/** The store card suppliers read: description, pavilion, contact and Telegram. */
export function StoreProfileFields({ scope }: { scope: "store" }) {
  const t = useTranslations("settings");
  const account = useAccount(scope);
  const save = useAccountActions(scope).storeProfile;
  const [profile, setProfile] = useState("");
  const [address, setAddress] = useState("");
  const [contactName, setContactName] = useState("");
  const [phone, setPhone] = useState("");
  const [telegram, setTelegram] = useState("");

  useEffect(() => {
    if (!account.data) return;
    setProfile(account.data.store?.profile ?? "");
    setAddress(account.data.address);
    setContactName(account.data.contact_name);
    setPhone(account.data.phone);
    setTelegram(account.data.store?.telegram_username ?? "");
  }, [account.data]);

  const submit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void save.mutateAsync({
      profile,
      address,
      contactName,
      phone,
      telegramUsername: telegram,
    });
  };

  return (
    <form onSubmit={submit} className="flex flex-col">
      <SettingsRow title={t("profile.storeDescription")} htmlFor="store-description">
        <Textarea
          id="store-description"
          value={profile}
          maxLength={300}
          rows={3}
          onChange={(event) => setProfile(event.target.value)}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow title={t("profile.storeAddress")} htmlFor="store-address">
        <Input
          id="store-address"
          value={address}
          maxLength={300}
          onChange={(event) => setAddress(event.target.value)}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow title={t("profile.storeContact")} htmlFor="store-contact">
        <Input
          id="store-contact"
          value={contactName}
          maxLength={120}
          onChange={(event) => setContactName(event.target.value)}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow title={t("profile.storePhone")} htmlFor="store-phone">
        <Input
          id="store-phone"
          type="tel"
          value={phone}
          maxLength={40}
          onChange={(event) => setPhone(event.target.value)}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <SettingsRow
        title={t("profile.storeTelegram")}
        description={t("profile.storeTelegramHint")}
        htmlFor="store-telegram"
      >
        <Input
          id="store-telegram"
          value={telegram}
          maxLength={128}
          onChange={(event) => setTelegram(event.target.value)}
          className="w-full sm:w-80"
        />
      </SettingsRow>
      <div className="flex justify-end border-t py-4">
        <Button type="submit" disabled={save.isPending || account.isPending}>
          {save.isPending ? t("saving") : t("profile.storeSave")}
        </Button>
      </div>
    </form>
  );
}
