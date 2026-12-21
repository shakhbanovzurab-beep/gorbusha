import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useLocale, useTranslations } from "use-intl";

import { apiErrorDescription } from "@/lib/api/error-description";
import { liveDomains } from "@/lib/api/query-domains";

import {
  changeAccountName,
  changeMinOrder,
  changeStoreProfile,
  changeSupplierProfile,
  deleteAccountAvatar,
  type PortalScope,
  putAccountAvatar,
  readAccount,
  type StoreProfileInput,
  type SupplierProfileInput,
} from "../api/account-api";
import { avatarProblem } from "./account-actions";
import { scaleAvatar } from "./scale-avatar";

export const ACCOUNT_KEY = ["account"] as const;

/** The account the current panel works in. */
export function useAccount(role: PortalScope | null) {
  return useQuery({
    queryKey: [...ACCOUNT_KEY, "view", role],
    queryFn: () => readAccount(role),
    enabled: role !== null,
    meta: liveDomains("account"),
  });
}

/** The account avatar: the browser crops the photo before the upload; the account view re-reads. */
export function useAccountAvatarActions(role: PortalScope | null) {
  const client = useQueryClient();
  const t = useTranslations("settings");
  const locale = useLocale();
  const failed = (error: unknown, key: "avatar.updateFailed" | "avatar.removeFailed") =>
    toast.error(t(key), { description: avatarProblem(error, t, locale) });

  const upload = useMutation({
    mutationFn: async (file: File) => {
      if (role === null) throw new Error("no account");
      return putAccountAvatar(role, await scaleAvatar(file));
    },
    onSuccess: () => void client.invalidateQueries({ queryKey: ACCOUNT_KEY }),
    onError: (error: unknown) => failed(error, "avatar.updateFailed"),
  });
  const remove = useMutation({
    mutationFn: async () => {
      if (role === null) throw new Error("no account");
      return deleteAccountAvatar(role);
    },
    onSuccess: () => void client.invalidateQueries({ queryKey: ACCOUNT_KEY }),
    onError: (error: unknown) => failed(error, "avatar.removeFailed"),
  });
  return { upload, remove };
}

/** Account writes: the visible name and the supplier's least order. */
export function useAccountActions(role: PortalScope | null) {
  const client = useQueryClient();
  const t = useTranslations("settingsTeam");
  const settings = useTranslations("settings");
  const saved = () => void client.invalidateQueries({ queryKey: ACCOUNT_KEY });
  const failed = (error: unknown) => toast.error(t("actionFailed"), { description: apiErrorDescription(error) });

  const name = useMutation({
    mutationFn: async (value: string) => {
      if (role === null) throw new Error("no account");
      return changeAccountName(role, value);
    },
    onSuccess: saved,
    onError: failed,
  });
  const minOrder = useMutation({
    mutationFn: (value: number) => changeMinOrder(role, value),
    onSuccess: saved,
    onError: (error: unknown) => toast.error(t("minOrderFailed"), { description: apiErrorDescription(error) }),
  });
  const supplierProfile = useMutation({
    mutationFn: (value: SupplierProfileInput) => changeSupplierProfile(role ?? "supplier", value),
    onSuccess: saved,
    onError: (error: unknown) => toast.error(settings("saveFailed"), { description: apiErrorDescription(error) }),
  });
  const storeProfile = useMutation({
    mutationFn: (value: StoreProfileInput) => changeStoreProfile(role ?? "store", value),
    onSuccess: saved,
    onError: (error: unknown) =>
      toast.error(settings("profile.storeSaveFailed"), { description: apiErrorDescription(error) }),
  });
  return { name, minOrder, storeProfile, supplierProfile };
}
