import { useEffect, useState } from "react";

import { useCallStore } from "../model/call-state";
import { duration } from "./format";

function Timer({ startedAt }: { startedAt: number | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => window.clearInterval(timer);
  }, []);
  const passed = startedAt === null ? 0 : Math.max(0, now - startedAt);
  return <span className="tabular-nums">{duration(Math.floor(passed / 1_000))}</span>;
}

/** Что сейчас со звонком: вызов, соединение, длительность, трудности со связью. */
export function CallStatusLine() {
  const status = useCallStore((state) => state.status);
  const video = useCallStore((state) => state.media === "video");
  const reconnecting = useCallStore((state) => state.reconnecting);
  const weak = useCallStore((state) => state.weak);
  const startedAt = useCallStore((state) => state.startedAt);

  if (status === "incoming") return video ? "Входящий видеозвонок" : "Входящий звонок";
  if (status === "outgoing") return "Вызов…";
  if (status === "connecting") return "Соединение…";
  if (reconnecting) return "Восстанавливаем связь…";
  return (
    <>
      <Timer startedAt={startedAt} />
      {weak ? " · слабая связь" : null}
    </>
  );
}
