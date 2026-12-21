"use client";

import { useStore } from "zustand";

import type { ResolvedThemeMode } from "@/lib/preferences/theme";

import { activeLook, type ThemeLook } from "../domain/appearance";
import { type AppearanceState, appearanceStore, isMasked } from "./appearance-store";

/** Подписка на часть внешнего вида: компонент перерисуется, только когда изменится выбранное. */
export function useAppearance<T>(selector: (state: AppearanceState) => T): T {
  return useStore(appearanceStore, selector);
}

/** Тема, которая показана сейчас: «Системная» уже разрешена в светлую или тёмную. */
export function useResolvedTheme(): ResolvedThemeMode {
  return useAppearance((state) => state.resolvedTheme);
}

/** Скрыты ли числа: режим стримера включён или его состояние ещё не известно. */
export function useStreamerMode(): boolean {
  return useAppearance(isMasked);
}

/** Палитра действующего набора темы: её берут рисунки, которые красят себя сами (диаграммы). */
export function useActivePalette(): ThemeLook["palette"] {
  return useAppearance((state) => activeLook(state.appearance, state.resolvedTheme === "dark").palette);
}
