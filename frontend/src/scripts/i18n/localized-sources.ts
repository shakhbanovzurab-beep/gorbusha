/**
 * Source that is fully localized, so the i18n check (`npm test`) holds it to the source rules (no hardcoded copy,
 * no physical direction classes, no fixed locales, mirrored arrows). A folder ends with "/". The list only
 * grows: each localization phase adds what it finished. The admin panel (Russian only) never joins it.
 */
export const LOCALIZED_SOURCES = [
  "src/i18n/",
  "src/hooks/use-ui-language.ts",
  "src/components/feedback.tsx",
  "src/components/markdown-editor/",
  "src/components/name-dialog.tsx",
  "src/features/shell/",
  "src/features/preferences/ui/layout-controls.tsx",
  "src/features/preferences/ui/preference-toggle.tsx",
  "src/features/leo/",
  "src/features/kanban/",
  "src/features/chats/",
  "src/features/settings/",
  "src/features/notifications/",
  "src/features/pwa/",
  "src/features/prices/",
  "src/features/notes/",
  "src/features/meetings/",
  "src/features/identity/",
  "src/features/workspace/domain/",
  "src/features/workspace/mocks/",
  "src/features/file-manager/",
  "src/features/calendar/",
  "src/features/upgrade/",
  "src/features/memory/",
  "src/features/support/",
  "src/components/meta-item.tsx",
  "src/components/emoji/",
  "src/app/pages/user/",
  "src/app/pages/standalone/",
  "src/app/errors/",
  "src/app/root/",
  "src/app/layouts/",
  "src/lib/navigation.tsx",
];

/**
 * Inside the localized source, files written for the Russian-only panels (admin and shop). They are Russian
 * by design and never translated, so their text stays in code (see docs/i18n.md).
 */
export const ADMIN_ONLY_SOURCES = [
  "src/features/shell/ui/admin-navigation.ts",
  "src/features/shell/ui/store-navigation.ts",
  "src/features/leo/domain/admin-suggestions.ts",
  "src/features/leo/domain/chart-values.ts",
  "src/features/leo/domain/report-titles.ts",
  "src/features/leo/ui/chart/leo-chart.tsx",
  "src/features/workspace/mocks/control.ts",
];
