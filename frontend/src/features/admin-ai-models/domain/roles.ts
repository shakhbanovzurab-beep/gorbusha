import type { ModelRole, RoleDefault } from "./contract";

/** The role's default when it is set. */
export function defaultOf(defaults: RoleDefault[], role: ModelRole): RoleDefault | undefined {
  return defaults.find((item) => item.role === role);
}
