import { useState } from "react";

import { BookOpen, ChevronDown, KeyRound, ShieldCheck, Webhook } from "lucide-react";

import { endpointsFor } from "../data/endpoints";
import type { ApiEndpointDoc } from "../data/endpoint-types";
import { scenariosFor } from "../data/scenarios";
import type { ApiAccount } from "../domain/contract";
import { API_PROFILES } from "../domain/profile";
import { CodeBlock } from "./code-block";
import { EndpointDetail } from "./endpoint-detail";

const SIGNATURE = `POST /webhooks/orders HTTP/1.1
X-Gorbusha-Event: order.created
X-Gorbusha-Delivery: dlv_8f3a
X-Gorbusha-Signature: t=1732180000,v1=5c2a…  // HMAC-SHA256(secret, "t.body")`;

function EndpointNav({
  endpoints,
  selected,
  onSelect,
}: {
  endpoints: ApiEndpointDoc[];
  selected: string;
  onSelect: (id: string) => void;
}) {
  const groups = new Map<string, ApiEndpointDoc[]>();
  for (const endpoint of endpoints) groups.set(endpoint.group, [...(groups.get(endpoint.group) ?? []), endpoint]);
  return (
    <nav aria-label="Маршруты API" className="flex flex-col gap-3">
      {[...groups.entries()].map(([group, list]) => (
        <div key={group} className="flex flex-col gap-1">
          <span className="px-1 font-medium text-muted-foreground text-xs uppercase tracking-wide">{group}</span>
          {list.map((endpoint) => (
            <button
              key={endpoint.id}
              type="button"
              onClick={() => onSelect(endpoint.id)}
              className={
                selected === endpoint.id
                  ? "flex items-center gap-2 rounded-md bg-muted px-2 py-1.5 text-start text-sm"
                  : "flex items-center gap-2 rounded-md px-2 py-1.5 text-start text-muted-foreground text-sm hover:bg-muted/60"
              }
            >
              <span className="w-10 shrink-0 font-mono text-xs">{endpoint.method}</span>
              <span className="truncate">{endpoint.title}</span>
            </button>
          ))}
        </div>
      ))}
    </nav>
  );
}

function Scenarios({ account }: { account: ApiAccount }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="flex items-center gap-2 font-medium text-sm">
        <BookOpen className="size-4" aria-hidden="true" />
        Готовые сценарии
      </h3>
      {scenariosFor(account).map((scenario) => (
        <details key={scenario.id} className="group rounded-lg border p-3">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm">
            <span>
              <span className="font-medium">{scenario.title}</span>
              <span className="block text-muted-foreground text-xs">{scenario.summary}</span>
            </span>
            <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
          </summary>
          <ol className="mt-3 flex flex-col gap-2">
            {scenario.steps.map((step, index) => (
              <li key={step.title} className="flex gap-2 text-sm">
                <span className="flex size-5 shrink-0 items-center justify-center rounded-full bg-muted text-muted-foreground text-xs">
                  {index + 1}
                </span>
                <span>
                  <span className="font-medium">{step.title}.</span> {step.text}
                  <code className="ms-1 rounded bg-muted px-1 py-0.5 font-mono text-xs">{step.endpoint}</code>
                </span>
              </li>
            ))}
          </ol>
        </details>
      ))}
    </section>
  );
}

/** Документация: авторизация, маршруты с примерами и сценарии интеграции для роли. */
export function DocsTab({ account }: { account: ApiAccount }) {
  const endpoints = endpointsFor(account);
  const [selected, setSelected] = useState(endpoints[0]?.id ?? "");
  const endpoint = endpoints.find((item) => item.id === selected) ?? endpoints[0];
  const profile = API_PROFILES[account];

  return (
    <div className="flex flex-col gap-5">
      <p className="text-muted-foreground text-sm">{profile.docsIntro}</p>

      <div className="grid gap-3 sm:grid-cols-3">
        <div className="flex flex-col gap-1 rounded-lg border p-3">
          <KeyRound className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="font-medium text-sm">Ключ в заголовке</span>
          <span className="text-muted-foreground text-xs">Authorization: Bearer sk_live_… на каждом запросе.</span>
        </div>
        <div className="flex flex-col gap-1 rounded-lg border p-3">
          <ShieldCheck className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="font-medium text-sm">Права и лимиты</span>
          <span className="text-muted-foreground text-xs">403 при нехватке права, 429 при превышении лимита.</span>
        </div>
        <div className="flex flex-col gap-1 rounded-lg border p-3">
          <Webhook className="size-4 text-muted-foreground" aria-hidden="true" />
          <span className="font-medium text-sm">Подпись событий</span>
          <span className="text-muted-foreground text-xs">HMAC-SHA256 и повтор до трёх раз при ошибке.</span>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-[13rem_1fr]">
        <div className="max-h-[26rem] overflow-y-auto md:pe-2">
          <EndpointNav endpoints={endpoints} selected={endpoint?.id ?? ""} onSelect={setSelected} />
        </div>
        {endpoint ? <EndpointDetail endpoint={endpoint} account={account} /> : null}
      </div>

      <CodeBlock code={SIGNATURE} label="Заголовки вебхука" />
      <Scenarios account={account} />
    </div>
  );
}
