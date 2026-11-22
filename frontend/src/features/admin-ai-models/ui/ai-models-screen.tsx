import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { AiModelsView } from "./ai-models-view";
import { LeoAgentPanel } from "./leo-agent-panel";

export function AiModelsScreen() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="sr-only">AI-модели</h1>
      <Tabs defaultValue="leo" className="flex flex-col gap-4">
        <TabsList variant="line" className="w-full justify-start border-b">
          <TabsTrigger value="leo" className="flex-none px-3">
            Агент Leo
          </TabsTrigger>
          <TabsTrigger value="models" className="flex-none px-3">
            Модели и расходы
          </TabsTrigger>
        </TabsList>
        <TabsContent value="leo">
          <LeoAgentPanel />
        </TabsContent>
        <TabsContent value="models">
          <AiModelsView />
        </TabsContent>
      </Tabs>
    </div>
  );
}
