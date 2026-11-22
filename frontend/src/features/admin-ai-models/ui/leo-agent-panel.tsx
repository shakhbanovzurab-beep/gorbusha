import { PlatformPromptsScreen } from "@/features/admin-platform-prompts/ui/platform-prompts-screen";

import { LeoModelCard } from "./leo-model-card";

/** The Leo agent system: its model, then the platform prompt draft, safety rules, features and versions. */
export function LeoAgentPanel() {
  return (
    <div className="flex flex-col gap-4">
      <LeoModelCard />
      <PlatformPromptsScreen embedded />
    </div>
  );
}
