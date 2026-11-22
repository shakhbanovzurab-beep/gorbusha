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
} from "@/components/ui/alert-dialog";

import type { PriceList } from "../domain/contracts";

interface DeletePriceDialogProps {
  priceList: PriceList | null;
  onClose: () => void;
  onConfirm: (priceList: PriceList) => void;
}

/** Asks before a price list and its products leave the account. */
export function DeletePriceDialog({ priceList, onClose, onConfirm }: DeletePriceDialogProps) {
  const t = useTranslations("prices");
  const common = useTranslations("common");

  return (
    <AlertDialog open={priceList !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{t("deleteDialog.title")}</AlertDialogTitle>
          <AlertDialogDescription>
            {t("deleteDialog.description", { name: priceList?.file_name ?? "" })}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>{common("actions.cancel")}</AlertDialogCancel>
          <AlertDialogAction
            variant="destructive"
            onClick={() => {
              if (priceList) onConfirm(priceList);
            }}
          >
            {t("deleteDialog.confirm")}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
