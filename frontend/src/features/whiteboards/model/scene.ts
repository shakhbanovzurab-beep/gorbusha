import type { Scene } from "../domain/contract";

export type SaveState = "loading" | "saved" | "saving" | "failed" | "too_large";
export type Person = { user_id: string; name: string };

/** One person even when they hold several live connections. */
export function uniquePeople(people: Person[]): Person[] {
  const byId = new Map<string, Person>();
  for (const person of people) if (!byId.has(person.user_id)) byId.set(person.user_id, person);
  return [...byId.values()];
}
export type Cursor = { identity: string; name: string; x: number; y: number };
export type SessionState = { save: SaveState; self: string; people: Person[]; cursors: Cursor[] };

export const PATCH_MS = 80;
export const SAVE_MS = 900;
export const RETRY_MS = 4_000;
export const CURSOR_MS = 60;

export type Element = { id: string; version: number };

export const isElement = (value: unknown): value is Element =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as Element).id === "string" &&
  Number.isFinite((value as Element).version);

export function mergeScene(
  latest: Scene,
  elements: Record<string, unknown>[],
  files: Record<string, unknown>,
  version: number,
): Scene {
  const byId = new Map<string, Record<string, unknown>>();
  for (const element of latest.elements) if (isElement(element)) byId.set(element.id, element);
  for (const element of elements) {
    if (!isElement(element)) continue;
    const known = byId.get(element.id);
    if (!known || !isElement(known) || known.version < element.version) {
      byId.set(element.id, element);
    }
  }
  return {
    elements: [...byId.values()],
    files: { ...latest.files, ...files },
    version,
    updated_at: latest.updated_at,
  };
}

export function changedElements(latest: Scene, sent: ReadonlyMap<string, number>) {
  return latest.elements.filter((element) => isElement(element) && sent.get(element.id) !== element.version);
}

export function changedFiles(latest: Scene, sent: ReadonlySet<string>) {
  return Object.entries(latest.files)
    .filter(([id]) => !sent.has(id))
    .map(([id, file]) => ({ id, ...(file as Record<string, unknown>) }));
}

export function seen(
  elements: readonly Record<string, unknown>[],
  files: readonly string[],
  sent: Map<string, number>,
  sentFiles: Set<string>,
) {
  for (const element of elements) if (isElement(element)) sent.set(element.id, element.version);
  for (const id of files) sentFiles.add(id);
}
