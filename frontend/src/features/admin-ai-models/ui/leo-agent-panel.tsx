import { PlatformPromptsScreen } from "@/features/admin-platform-prompts/ui/platform-prompts-screen";

import { LeoModelCard } from "./leo-model-card";

/** The Leo agent system: its models and the platform prompt editor. */
export function LeoAgentPanel() {
  return (
    <div className="flex flex-col gap-4">
      <LeoModelCard />
      <PlatformPromptsScreen embedded />
    </div>
  );
}
