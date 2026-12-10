import type { AiModel, ModelRole, RoleDefault } from "./contract";

/** The role a model can serve: Leo's model and the platform's transcription model. */
export type RoleNeed = { id: ModelRole; label: string; vision: boolean };

/** Models that can answer Leo: switched on, standard, and able to read pictures. */
export function candidatesFor(models: AiModel[], vision: boolean): AiModel[] {
  return models.filter(
    (model) =>
      model.enabled &&
      model.tier === "standard" &&
      model.capabilities.includes("text") &&
      (!vision || model.capabilities.includes("vision")),
  );
}

/** Models that can transcribe meetings: switched on and standard. Scribe reads audio, not text. */
export function transcriptCandidates(models: AiModel[]): AiModel[] {
  return models.filter((model) => model.enabled && model.tier === "standard");
}

/** Whether a model is held by any role's default or fallback. */
export function heldByDefaults(defaults: RoleDefault[], modelId: string): boolean {
  return defaults.some((item) => item.model_id === modelId || item.fallback_model_id === modelId);
}

/** The role's default when it is set. */
export function defaultOf(defaults: RoleDefault[], role: ModelRole): RoleDefault | undefined {
  return defaults.find((item) => item.role === role);
}
