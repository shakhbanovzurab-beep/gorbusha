import type { LucideIcon } from "lucide-react";

import { PlaceholderState } from "@/components/page-placeholder";

/** Заголовок и честная заглушка нового раздела: экраны этой ветки ещё не спроектированы. */
export function CommercePlaceholder({ title, icon }: { title: string; icon: LucideIcon }) {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-3xl leading-none tracking-tight">{title}</h1>
      <PlaceholderState title={title} icon={icon} />
    </div>
  );
}
