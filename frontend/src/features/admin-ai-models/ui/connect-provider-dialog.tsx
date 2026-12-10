"use client";

import { type FormEvent, useState, useTransition } from "react";

import { KeyRound } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";

import { connectProvider } from "../model/catalogue-actions";

/** Opens a form that checks and stores the operator's OpenRouter token. */
export function ConnectProviderDialog() {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          <KeyRound aria-hidden="true" />
          Подключить ключ
        </Button>
      </DialogTrigger>
      <DialogContent>{open ? <ConnectProviderForm onDone={() => setOpen(false)} /> : null}</DialogContent>
    </Dialog>
  );
}

function ConnectProviderForm({ onDone }: { onDone: () => void }) {
  const [key, setKey] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [saving, startSaving] = useTransition();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setProblem(null);
    startSaving(async () => {
      const failure = await connectProvider(key);
      if (failure === null) onDone();
      else setProblem(failure);
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <DialogHeader>
        <DialogTitle>Ключ OpenRouter</DialogTitle>
      </DialogHeader>
      <p className="text-muted-foreground text-sm">
        Проверим ключ по OpenRouter, сохраним зашифрованным и сразу покажем баланс. Рабочие вызовы моделей получат его
        без перезапуска.
      </p>
      <Input
        type="password"
        autoComplete="off"
        spellCheck={false}
        placeholder="sk-or-v1-…"
        value={key}
        onChange={(event) => setKey(event.currentTarget.value)}
        aria-label="API-ключ OpenRouter"
        required
        minLength={8}
        maxLength={256}
      />
      {problem ? <p className="text-destructive text-sm">{problem}</p> : null}
      <DialogFooter>
        <Button type="submit" disabled={saving || key.trim().length < 8}>
          {saving ? <Spinner /> : null}
          Подключить
        </Button>
      </DialogFooter>
    </form>
  );
}
