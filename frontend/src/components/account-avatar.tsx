import { cn } from "cn";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { getInitials } from "@/lib/utils";

/** One avatar for an account: its uploaded image, or the account's initials. */
export function AccountAvatar({ name, src, className }: { name: string; src?: string | null; className?: string }) {
  return (
    <Avatar className={cn("size-8 shrink-0 rounded-lg", className)}>
      {src ? <AvatarImage src={src} alt="" className="rounded-lg object-cover" /> : null}
      <AvatarFallback className="rounded-lg font-medium text-muted-foreground text-xs">
        {getInitials(name || "?")}
      </AvatarFallback>
    </Avatar>
  );
}
