"use client";

import { useState } from "react";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, LayoutDashboard, Plus, Trash2 } from "lucide-react";
import { useFormatter, useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { Link, usePathname, useRouter } from "@/lib/navigation";

import type { TemplateId } from "../domain/templates";
import { createBoard, duplicateBoard, removeBoard } from "../model/actions";
import { useWhiteboards } from "../model/use-whiteboard";

const baseOf = (path: string) => (path.startsWith("/store") ? "/store" : "/app");

export function WhiteboardsScreen() {
  const t = useTranslations("whiteboards");
  const format = useFormatter();
  const router = useRouter();
  const path = usePathname();
  const base = baseOf(path);
  const client = useQueryClient();
  const boards = useWhiteboards();
  const [creating, setCreating] = useState(false);
  const [title, setTitle] = useState("");
  const [template, setTemplate] = useState<TemplateId>("blank");
  const create = useMutation({
    mutationFn: ({ name, template }: { name: string; template: TemplateId }) => createBoard(name, template),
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
        <h1 className="me-auto font-semibold text-2xl tracking-tight">{t("title")}</h1>
        <Button onClick={() => setCreating(true)}>
          <Plus data-icon="inline-start" />
          {t("new")}
        </Button>
      </header>

      {boards.isLoading ? <Spinner className="mx-auto my-16" /> : null}
      {boards.data?.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed p-12 text-center">
          <LayoutDashboard className="size-8 text-muted-foreground" />
          <p className="font-medium">{t("emptyTitle")}</p>
          <p className="max-w-md text-muted-foreground text-sm">{t("emptyText")}</p>
        </div>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {boards.data?.map((board) => (
          <div key={board.id} className="group relative flex flex-col gap-2 rounded-xl border p-4 hover:bg-muted/30">
            <Link href={`${base}/whiteboards/${board.id}`} className="flex min-h-24 flex-col gap-2">
              <span className="line-clamp-2 font-medium">{board.title || t("untitled")}</span>
              <span className="mt-auto text-muted-foreground text-xs">
                {format.dateTime(new Date(board.updated_at), { dateStyle: "medium" })}
              </span>
            </Link>
            <div className="flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t("duplicate")}
                onClick={() => duplicate.mutate(board.id)}
              >
                <Copy />
              </Button>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={t("delete")}
                onClick={() => {
                  if (window.confirm(`${t("delete")}: ${board.title}`)) remove.mutate(board.id);
                }}
              >
                <Trash2 />
              </Button>
            </div>
          </div>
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
          <label htmlFor="board-template" className="flex flex-col gap-1 text-sm">
            <span className="text-muted-foreground">{t("new")}</span>
            <select
              id="board-template"
              value={template}
              onChange={(event) => setTemplate(event.target.value as TemplateId)}
              className="h-9 rounded-lg border bg-background px-2"
            >
              <option value="blank">{t("templates.blank")}</option>
              <option value="flow">{t("templates.flow")}</option>
              <option value="retro">{t("templates.retro")}</option>
            </select>
          </label>
          <DialogFooter>
            <Button
              disabled={create.isPending}
              onClick={() => create.mutate({ name: title.trim() || t("untitled"), template })}
            >
              {t("new")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
