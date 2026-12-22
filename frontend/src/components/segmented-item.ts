import { cn } from "cn";

/** Одна кнопка дорожки; ей же оформляются ссылки, когда выбор хранится в адресе. */
export const segmentedItemClass = (active: boolean) =>
  cn(
    "flex h-7 flex-1 shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-md px-2.5 text-sm outline-none transition-colors focus-visible:ring-2 focus-visible:ring-ring sm:flex-none sm:px-3",
    active ? "bg-background font-medium text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground",
  );
