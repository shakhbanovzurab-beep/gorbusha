/** The settings dialog's sections, in the order its navigation lists them. */
const SETTINGS_SECTIONS = [
  "account",
  "appearance",
  "notifications",
  "privacy",
  "billing",
  "usage",
  "leo",
  "connectors",
  "mcp",
  "tools",
  "hotkeys",
  "api",
] as const;
export type SettingsSection = (typeof SETTINGS_SECTIONS)[number];
