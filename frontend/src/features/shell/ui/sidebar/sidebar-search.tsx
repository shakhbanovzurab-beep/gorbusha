"use client";

import * as React from "react";

import { Loader2, Search } from "lucide-react";
import { useTranslations } from "use-intl";

import {
  Command,
  CommandDialog,
  CommandGroup,
  CommandInput,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import { Kbd } from "@/components/ui/kbd";
import { useSidebar } from "@/components/ui/sidebar";
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar-menu";
import { askLeo } from "@/features/leo/model/leo-questions";
import { useModules } from "@/features/settings/model/modules-store";
import { useRouter } from "@/lib/navigation";
import type { Panel } from "@/lib/panel";

import { searchEverything } from "../../model/search/run-search";
import type { GlobalAnswer } from "../../model/search/types";
import { navUrlEnabled, type NavGroup } from "../navigation";
import { AskLeoItem } from "./ask-leo-item";
import { SearchHitItem } from "./search-hit-item";
import { SearchPageGroups } from "./search-page-groups";
import { itemMatches, panelSearchItems, type SearchItem } from "./search-pages";
import { SOURCE_MODULE, sourceLabel } from "./search-source-meta";

/**
 * The cabinet's one search: pages of the sidebar and the real things behind them —
 * notes, tasks, files, mail, calendar, messages, products, orders and the operator's directory.
 */
export function SidebarSearch({ panel, extraGroups = [] }: { panel: Panel; extraGroups?: NavGroup[] }) {
  const t = useTranslations("shell");
  const modules = useModules(panel === "store" ? "store" : "dashboard");
  const searchItems = panelSearchItems(panel, t, extraGroups).filter((item) => navUrlEnabled(item.url, modules));
  const recommendations = searchItems.filter((item) => !item.disabled);
  const [open, setOpen] = React.useState(false);
  const [query, setQuery] = React.useState("");
  const [content, setContent] = React.useState<GlobalAnswer | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [failed, setFailed] = React.useState(0);
  const request = React.useRef(0);
  const router = useRouter();
  const { setOpenMobile } = useSidebar();

  React.useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if ((e.key === "k" || e.key === "j") && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((prev) => !prev);
      }
    };
    document.addEventListener("keydown", down);
    return () => document.removeEventListener("keydown", down);
  }, []);

  React.useEffect(() => {
    const text = query.trim();
    if (!open || text.length < 2) {
      request.current += 1;
      return;
    }
    const id = ++request.current;
    const timer = setTimeout(() => {
      setContent(null);
      setFailed(0);
      setLoading(true);
      void searchEverything(panel, text)
        .then((answer) => {
          if (request.current !== id) return;
          setContent(answer);
          setFailed(answer.failed);
        })
        .catch(() => {
          if (request.current !== id) return;
          setContent(null);
          setFailed(1);
        })
        .finally(() => {
          if (request.current === id) setLoading(false);
        });
    }, 180);
    return () => clearTimeout(timer);
  }, [open, panel, query]);

  const changeQuery = (value: string) => {
    setQuery(value);
    request.current += 1;
    setContent(null);
    setFailed(0);
    setLoading(false);
  };

  const handleOpenChange = (value: boolean) => {
    setOpen(value);
    if (!value) {
      request.current += 1;
      setQuery("");
      setContent(null);
      setLoading(false);
    }
  };

  const close = () => {
    handleOpenChange(false);
    setOpenMobile(false);
  };

  const handleAsk = () => {
    close();
    askLeo(query.trim());
  };

  const handleSelect = (item: SearchItem) => {
    if (item.disabled) return;
    close();
    if (item.newTab) window.open(item.url, "_blank", "noopener,noreferrer");
    else router.push(item.url);
  };

  const openResult = (href: string) => {
    close();
    router.push(href);
  };

  const question = query.trim();
  const pages = question ? searchItems.filter((item) => itemMatches(item, question)) : recommendations;
  const groups = (content?.groups ?? []).filter((group) => {
    const key = SOURCE_MODULE[group.source];
    return key === undefined || modules[key];
  });
  const nothingFound =
    question.length >= 2 && !loading && content !== null && groups.length === 0 && pages.length === 0;

  return (
    <>
      <SidebarMenu>
        <SidebarMenuItem>
          <SidebarMenuButton
            variant="outline"
            tooltip={t("search.label")}
            aria-label={t("search.label")}
            aria-keyshortcuts="Meta+K Control+K Meta+J Control+J"
            onClick={() => handleOpenChange(true)}
            className="text-muted-foreground"
          >
            <Search className="text-sidebar-foreground" />
            <span className="flex-1">{t("search.placeholder")}</span>
            <Kbd className="group-data-[collapsible=icon]:hidden">⌘K</Kbd>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
      <CommandDialog open={open} onOpenChange={handleOpenChange}>
        <Command shouldFilter={false}>
          <CommandInput placeholder={t("search.placeholder")} value={query} onValueChange={changeQuery} />
          <CommandList>
            <SearchPageGroups items={pages} onSelect={handleSelect} />
            {question.length >= 2 && loading ? (
              <div className="flex items-center gap-2 px-2 py-3 text-muted-foreground text-sm" role="status">
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                {t("search.searching")}
              </div>
            ) : null}
            {groups.map((group, index) => (
              <React.Fragment key={group.source}>
                {(index > 0 || pages.length > 0) && <CommandSeparator />}
                <CommandGroup heading={sourceLabel(group.source, panel, t)}>
                  {group.hits.map((hit) => (
                    <SearchHitItem key={`${hit.source}:${hit.id}`} hit={hit} query={question} onSelect={openResult} />
                  ))}
                </CommandGroup>
              </React.Fragment>
            ))}
            {nothingFound ? (
              <p className="px-2 py-6 text-center text-muted-foreground text-sm">{t("search.nothingFound")}</p>
            ) : null}
            {failed > 0 && (content === null || failed === content.total) ? (
              <p className="px-2 py-3 text-center text-destructive text-xs">{t("search.failed")}</p>
            ) : null}
            {question ? <AskLeoItem question={question} onAsk={handleAsk} /> : null}
          </CommandList>
        </Command>
      </CommandDialog>
    </>
  );
}
