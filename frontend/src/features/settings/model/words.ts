import type { useTranslations } from "use-intl";

/*
 * The catalogs the model's actions word their toasts with. Actions are plain functions, so the Client
 * Component that calls one passes its translator in (`useTranslations("settings")` and so on).
 */

export type SettingsWords = ReturnType<typeof useTranslations<"settings">>;
export type ConnectorWords = ReturnType<typeof useTranslations<"settingsConnectors">>;
