"use client";

import { useSyncExternalStore } from "react";

import { prefersReducedMotion, subscribeMotionPreference } from "@/lib/motion-preference";

/*
 * Человек попросил меньше двигать экран (в системе или в настройках внешнего вида): сортируемые карточки,
 * колонки и подзадачи встают на место без сдвига. dnd-kit двигает их через Web Animations, поэтому общее
 * CSS-правило кабинета их не касается.
 */

export const useReducedMotion = () =>
  useSyncExternalStore(subscribeMotionPreference, prefersReducedMotion, () => false);

/** Перестановка без анимации — для `useSortable({ transition })`. */
export const STILL = { duration: 0, easing: "linear", idle: false };
