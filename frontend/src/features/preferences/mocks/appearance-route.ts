import { APPEARANCE_DEFAULTS, type AppearancePatch, applyPatch } from "../domain/appearance";

let saved = { appearance: APPEARANCE_DEFAULTS, revision: 0, updated_at: null as string | null };

const answer = () => Response.json({ ...saved.appearance, revision: saved.revision, updated_at: saved.updated_at });

function save(appearance: typeof APPEARANCE_DEFAULTS) {
  saved = { appearance, revision: saved.revision + 1, updated_at: new Date().toISOString() };
  return answer();
}

/** Settings › Appearance в разработке: как identity — частичное изменение, ревизия, сброс к умолчаниям. */
export const appearanceRoute = {
  GET: () => answer(),
  async PATCH(request: Request) {
    return save(applyPatch(saved.appearance, (await request.json()) as AppearancePatch));
  },
  DELETE: () => save(APPEARANCE_DEFAULTS),
};
