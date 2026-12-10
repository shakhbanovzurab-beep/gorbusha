import { PlatformPromptsScreen } from "@/features/admin-platform-prompts/ui/platform-prompts-screen";

import { LeoModelCard } from "./leo-model-card";
import { ModelsTable } from "./models-table";

/** The Leo agent system: its models, the catalogue and the platform prompt editor. */
export function LeoAgentPanel() {
  return (
    <div className="flex flex-col gap-4">
      <LeoModelCard />
      <ModelsTable />
      <PlatformPromptsScreen embedded />
    </div>
  );
}
