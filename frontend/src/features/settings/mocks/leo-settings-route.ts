import type { LeoSettings, LeoSettingsPatch } from "../domain/leo-settings-contract";

let settings: LeoSettings = {
  leo_model: "auto",
  response_language: "ru",
  response_length: "balanced",
  web_search: true,
  voice_mode: true,
  knowledge_base_search: true,
  connected_services_search: true,
  autonomy: true,
};

/** The settings panel's Leo section in development: a saved answer style and the advanced switches. */
export const leoSettingsRoute = {
  GET: () => Response.json(settings),
  async PATCH(request: Request) {
    const patch = (await request.json()) as LeoSettingsPatch;
    settings = {
      ...settings,
      ...Object.fromEntries(Object.entries(patch).filter(([, value]) => value !== null && value !== undefined)),
    };
    return Response.json(settings);
  },
};
