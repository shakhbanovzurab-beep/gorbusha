import { cn } from "cn";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";

import { initialOf, toneOf } from "../domain/people";

/** Аватар отправителя: первая буква или эмодзи имени на постоянном для адреса цвете. */
export function SenderAvatar({ name, address, className }: { name: string; address: string; className?: string }) {
  return (
    <Avatar className={cn("size-9", className)}>
      <AvatarFallback className={cn("font-medium text-primary-foreground text-sm", toneOf(address))}>
        {initialOf(name, address)}
      </AvatarFallback>
    </Avatar>
  );
}
