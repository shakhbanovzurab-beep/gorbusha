import { cn } from "cn";

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";
import { getInitials } from "@/lib/utils";

/** One avatar for an account: its uploaded image, or the account's initials. */
export function AccountAvatar({
  name,
  src,
  className,
  shape = "rounded",
}: {
  name: string;
  src?: string | null;
  className?: string;
  shape?: "rounded" | "circle";
}) {
  const corners = shape === "circle" ? "rounded-full" : "rounded-lg";
  return (
    <Avatar className={cn("size-8 shrink-0", corners, className)}>
      {src ? <AvatarImage src={src} alt="" className={cn(corners, "object-cover")} /> : null}
      <AvatarFallback className={cn(corners, "font-medium text-muted-foreground text-xs")}>
        {getInitials(name || "?")}
      </AvatarFallback>
    </Avatar>
  );
}
