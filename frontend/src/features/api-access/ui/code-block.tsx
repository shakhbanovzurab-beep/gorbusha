import { useState } from "react";

import { Check, Copy } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { copyText } from "@/lib/copy-text";

/** Моноширинный пример запроса или ответа с копированием одним нажатием. */
export function CodeBlock({ code, label, className }: { code: string; label?: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void copyText(code).then(
      () => {
        setCopied(true);
        toast.success("Скопировано");
        window.setTimeout(() => setCopied(false), 1500);
      },
      () => toast.error("Не удалось скопировать"),
    );
  };

  return (
    <div className={className}>
      <div className="flex items-center justify-between gap-2 rounded-t-lg border border-b-0 bg-muted/50 px-2.5 py-1">
        <span className="font-mono text-muted-foreground text-xs">{label ?? "JSON"}</span>
        <Button type="button" variant="ghost" size="icon-xs" aria-label="Скопировать" onClick={copy}>
          {copied ? <Check /> : <Copy />}
        </Button>
      </div>
      <pre className="max-h-72 overflow-auto rounded-b-lg border bg-card p-3 font-mono text-xs leading-relaxed">
        <code>{code}</code>
      </pre>
    </div>
  );
}
