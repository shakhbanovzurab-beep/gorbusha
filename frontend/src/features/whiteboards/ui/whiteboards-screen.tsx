"use client";

import { useState } from "react";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Shapes } from "lucide-react";
import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { usePathname, useRouter } from "@/lib/navigation";

import { createBoard, duplicateBoard, removeBoard } from "../model/actions";
import { useWhiteboards } from "../model/use-whiteboard";
import { WhiteboardCard } from "./whiteboard-card";

const baseOf = (path: string) => (path.startsWith("/store") ? "/store" : "/app");

export function WhiteboardsScreen() {
  const t = useTranslations("whiteboards");
  const router = useRouter();
  const path = usePathname();
  const base = baseOf(path);
  const client = useQueryClient();
  const boards = useWhiteboards();
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const create = useMutation({
    mutationFn: createBoard,
    onSuccess: (board) => {
      void client.invalidateQueries({ queryKey: ["whiteboards", "list"] });
      setCreating(false);
      setTitle("");
      router.push(`${base}/whiteboards/${board.id}`);
    },
  });
  const duplicate = useMutation({
    mutationFn: duplicateBoard,
    onSuccess: () => void client.invalidateQueries({ queryKey: ["whiteboards", "list"] }),
  });
  const remove = useMutation({
    mutationFn: removeBoard,
    onSuccess: () => void client.invalidateQueries({ queryKey: ["whiteboards", "list"] }),
  });

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-center gap-2">
        <h1 className="me-auto font-semibold text-xl tracking-tight max-md:sr-only sm:text-2xl">{t("title")}</h1>
        <Button className="max-md:w-full" onClick={() => setCreating(true)}>
          <Plus data-icon="inline-start" />
          {t("new")}
        </Button>
      </header>

      {boards.isLoading ? <Spinner className="mx-auto my-16" /> : null}
      {boards.data?.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed p-12 text-center">
          <Shapes className="size-8 text-muted-foreground" />
          <p className="font-medium">{t("emptyTitle")}</p>
          <p className="max-w-md text-muted-foreground text-sm">{t("emptyText")}</p>
        </div>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {boards.data?.map((board) => (
          <WhiteboardCard
            key={board.id}
            board={board}
            href={`${base}/whiteboards/${board.id}`}
            onDuplicate={() => duplicate.mutate(board.id)}
            onDelete={() => remove.mutate(board.id)}
          />
        ))}
      </div>

      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{t("new")}</DialogTitle>
          </DialogHeader>
          <Input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder={t("untitled")}
            maxLength={120}
            autoFocus
          />
          <DialogFooter>
            <Button disabled={create.isPending} onClick={() => create.mutate(title.trim() || t("untitled"))}>
              {t("new")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
