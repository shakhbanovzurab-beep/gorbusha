export type Whiteboard = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type Scene = {
  elements: Record<string, unknown>[];
  files: Record<string, unknown>;
  version: number;
  updated_at: string | null;
};

export type SceneDraft = {
  elements: Record<string, unknown>[];
  files: Record<string, unknown>;
  version: number;
};

export type BoardMessage =
  | { type: "hello"; user_id: string; name: string }
  | { type: "joined"; user_id: string; name: string; from?: string }
  | { type: "left"; user_id: string; from?: string }
  | { type: "presence"; people: { user_id: string; name: string }[] }
  | {
      type: "patch" | "scene";
      elements: Record<string, unknown>[];
      files: Record<string, Record<string, unknown>>;
      from?: string;
    }
  | { type: "saved"; version: number; from?: string }
  | { type: "cursor"; x: number; y: number; from: string };
