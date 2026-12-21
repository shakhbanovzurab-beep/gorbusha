"use client";

import type { ComponentProps } from "react";

import { cn } from "cn";

import { ContextMenuTrigger as MenuTrigger } from "@/components/ui/context-menu";
import { useLongPressMenu } from "@/hooks/use-long-press-menu";

/**
 * Триггер контекстного меню для всего кабинета: правая кнопка мыши на компьютере и долгое нажатие пальцем на
 * телефоне и планшете открывают одно и то же меню. Системная выноска iOS над элементом не появляется.
 */
export function ContextMenuTrigger({ className, ...props }: ComponentProps<typeof MenuTrigger>) {
  const longPress = useLongPressMenu();
  return <MenuTrigger {...props} {...longPress} className={cn("[-webkit-touch-callout:none]", className)} />;
}
