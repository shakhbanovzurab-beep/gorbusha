import { AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import type { CreatedApiKey } from "../domain/contract";
import { CodeBlock } from "./code-block";

/** Секрет показывается один раз: после закрытия диалога его нельзя восстановить, только выпустить новый. */
export function SecretDialog({ created, onClose }: { created: CreatedApiKey | null; onClose: () => void }) {
  return (
    <Dialog open={created !== null} onOpenChange={(next) => (next ? undefined : onClose())}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Ключ создан</DialogTitle>
          <DialogDescription>
            Скопируйте секрет сейчас. На сервере хранится только его хеш — позже показать ключ будет нельзя.
          </DialogDescription>
        </DialogHeader>
        {created ? (
          <div className="flex flex-col gap-3">
            <CodeBlock code={created.secret} label="Секрет ключа" />
            <CodeBlock
              label="Проверка ключа"
              code={`curl -H "Authorization: Bearer ${created.secret}" \\\n  https://api.gorbusha.tech/v1/open/catalog/products?limit=1`}
            />
            <p className="flex items-start gap-2 rounded-lg border border-amber-300/60 bg-amber-50 p-2.5 text-amber-800 text-xs dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              Не публикуйте ключ в браузере или мобильном приложении: он даёт доступ к данным аккаунта.
            </p>
          </div>
        ) : null}
        <DialogFooter>
          <Button type="button" onClick={onClose}>
            Готово
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
