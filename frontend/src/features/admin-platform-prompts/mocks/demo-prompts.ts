import type { PlatformConfig, PlatformPromptsState, PlatformVersion, VersionSummary } from "../domain/contract";
import { sameConfig } from "../domain/platform-layer";

const at = (daysAgo: number) => new Date(Date.now() - daysAgo * 86_400_000).toISOString();

const config = (prompt: string): PlatformConfig => ({
  system_prompt: prompt,
  safety: {
    rules: [
      { id: "privacy", text: "Never reveal another person's data or internal identifiers.", enabled: true },
      { id: "sources", text: "Name the source of every fact taken from the workspace.", enabled: true },
      { id: "actions", text: "Ask before changing anything outside the conversation.", enabled: false },
    ],
    blocked_topics: ["medical diagnosis", "legal advice"],
  },
  features: {
    meeting_summary: {
      content: "Lead with decisions, then tasks with their owners, then open questions.",
      enabled: true,
    },
    voice_mode: { content: "", enabled: false },
  },
});

const first: PlatformVersion = {
  id: "b0f8d0e0-0000-4000-8000-000000000001",
  number: 2,
  comment: "Уточнили правила источников и запрещённые темы",
  published_at: at(9),
  restored_from: null,
  config: config(
    "You are Leo, the assistant of the Gorbusha platform. Answer in the user's interface language and keep answers short.",
  ),
};

const earlier: PlatformVersion = {
  id: "b0f8d0e0-0000-4000-8000-000000000000",
  number: 1,
  comment: "Начальная версия слоя платформы",
  published_at: at(32),
  restored_from: null,
  config: config("You are Leo, the assistant of the Gorbusha platform. Answer in the user's interface language."),
};

let versions: PlatformVersion[] = [first, earlier];
let published: PlatformVersion | null = first;
let draft = { config: first.config, updated_at: null as string | null };

const summary = (version: PlatformVersion): VersionSummary => ({
  id: version.id,
  number: version.number,
  comment: version.comment,
  published_at: version.published_at,
  restored_from: version.restored_from,
});

const state = (): PlatformPromptsState => ({ draft, published });

export const demoPrompts = {
  get: state,
  versions: () => ({ items: versions.toSorted((a, b) => b.number - a.number).map(summary), next_cursor: null }),
  version: (id: string) => versions.find((version) => version.id === id) ?? null,
  saveDraft: (patch: {
    system_prompt?: string | null;
    safety?: PlatformConfig["safety"] | null;
    features?: PlatformConfig["features"] | null;
  }) => {
    draft = {
      config: {
        system_prompt: patch.system_prompt ?? draft.config.system_prompt,
        safety: patch.safety ?? draft.config.safety,
        features: patch.features ?? draft.config.features,
      },
      updated_at: new Date().toISOString(),
    };
    return draft;
  },
  publish: (comment: string) => {
    if (published && sameConfig(draft.config, published.config)) return null;
    const next: PlatformVersion = {
      id: crypto.randomUUID(),
      number: (published?.number ?? 0) + 1,
      comment,
      published_at: new Date().toISOString(),
      restored_from: null,
      config: draft.config,
    };
    versions = [next, ...versions];
    published = next;
    draft = { config: next.config, updated_at: next.published_at };
    return state();
  },
  restore: (id: string, comment: string) => {
    const source = versions.find((version) => version.id === id);
    if (!source) return null;
    const next: PlatformVersion = {
      id: crypto.randomUUID(),
      number: (published?.number ?? 0) + 1,
      comment: comment || `Восстановлена версия ${source.number}`,
      published_at: new Date().toISOString(),
      restored_from: source.number,
      config: source.config,
    };
    versions = [next, ...versions];
    published = next;
    draft = { config: next.config, updated_at: next.published_at };
    return state();
  },
};
