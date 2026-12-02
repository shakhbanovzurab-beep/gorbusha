import { Badge } from "@/components/ui/badge";

import type { ApiEndpointDoc } from "../data/endpoint-types";
import type { ApiAccount } from "../domain/contract";
import { json } from "../domain/format";
import { scopeLabel } from "../domain/scopes";
import { CodeBlock } from "./code-block";
import { Playground } from "./playground";

const METHOD_TONE: Record<string, string> = {
  GET: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
  POST: "bg-blue-500/10 text-blue-700 dark:text-blue-400",
  PUT: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
  PATCH: "bg-violet-500/10 text-violet-700 dark:text-violet-400",
  DELETE: "bg-destructive/10 text-destructive",
};

const curl = (endpoint: ApiEndpointDoc) => {
  const body = endpoint.requestBody
    ? ` \\\n  -H "Content-Type: application/json" \\\n  -d '${json(endpoint.requestBody)}'`
    : "";
  return `curl -X ${endpoint.method} "https://api.gorbusha.tech${endpoint.path}" \\\n  -H "Authorization: Bearer $GORBUSHA_API_KEY"${body}`;
};

/** Один маршрут: право, примеры запроса и ответа, curl и пробный вызов. */
export function EndpointDetail({ endpoint, account }: { endpoint: ApiEndpointDoc; account: ApiAccount }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded px-1.5 py-0.5 font-mono font-semibold text-xs ${METHOD_TONE[endpoint.method]}`}>
            {endpoint.method}
          </span>
          <code className="break-all font-mono text-sm">{endpoint.path}</code>
        </div>
        <h3 className="font-medium">{endpoint.title}</h3>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="font-normal">
            {scopeLabel(endpoint.scope)}
          </Badge>
          <span className="font-mono text-muted-foreground text-xs">{endpoint.scope}</span>
        </div>
        <p className="text-muted-foreground text-sm">{endpoint.description}</p>
      </div>

      {endpoint.method === "GET" ? <Playground account={account} path={endpoint.path} /> : null}

      {endpoint.requestBody ? <CodeBlock code={json(endpoint.requestBody)} label="Тело запроса" /> : null}
      <CodeBlock code={json(endpoint.sampleResponse)} label="Пример ответа" />
      <CodeBlock code={curl(endpoint)} label="curl" />
    </div>
  );
}
