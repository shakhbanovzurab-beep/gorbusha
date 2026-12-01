import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

import type { WebhookEndpoint } from "../domain/contract";
import { CodeBlock } from "./code-block";

/** Секрет подписи вебхука показывается один раз: им проверяется заголовок X-Gorbusha-Signature. */
export function WebhookSecretDialog({ endpoint, onClose }: { endpoint: WebhookEndpoint | null; onClose: () => void }) {
  return (
    <Dialog open={endpoint !== null} onOpenChange={(next) => (next ? undefined : onClose())}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Вебхук создан</DialogTitle>
          <DialogDescription>
            Сохраните секрет подписи. Он нужен, чтобы отличить запрос платформы от чужого. Позже виден только префикс.
          </DialogDescription>
        </DialogHeader>
        {endpoint?.secret ? <CodeBlock code={endpoint.secret} label="Секрет подписи" /> : null}
        <p className="text-muted-foreground text-xs">
          Проверка: HMAC-SHA256 от строки <code>t + "." + body</code> с этим секретом должна совпасть с <code>v1</code>{" "}
          в заголовке <code>X-Gorbusha-Signature</code>.
        </p>
        <DialogFooter>
          <Button type="button" onClick={onClose}>
            Готово
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
