import { useEffect } from "react";

import { useSearchParams } from "react-router";
import { toast } from "sonner";

import { acceptCall, declineCall } from "../model/call";
import { useCallStore } from "../model/call-state";

// За это время сокет подключится и сервер повторит вызов, если тот ещё звонит.
const RINGS_WITHIN_MS = 12_000;

/**
 * Приложение открыли из уведомления о звонке: `?call=<id>` — показать его, `&answer=1` — сразу принять,
 * `&decline=1` — отклонить. Вызов приходит по сокету чуть позже адреса; не пришёл — значит, уже закончился.
 */
export function useCallIntent(): void {
  const [params, setParams] = useSearchParams();
  const wanted = params.get("call");
  const answer = params.get("answer") === "1";
  const decline = params.get("decline") === "1";
  const ringing = useCallStore((state) => state.callId === wanted && state.status === "incoming");

  useEffect(() => {
    if (wanted === null) return;
    const forget = () =>
      setParams(
        (now) => {
          now.delete("call");
          now.delete("answer");
          now.delete("decline");
          return now;
        },
        { replace: true },
      );
    if (ringing) {
      forget();
      if (decline) declineCall();
      else if (answer) void acceptCall();
      return;
    }
    const timer = window.setTimeout(() => {
      forget();
      if (useCallStore.getState().status === "idle") toast.info("Звонок уже завершён");
    }, RINGS_WITHIN_MS);
    return () => window.clearTimeout(timer);
  }, [wanted, answer, decline, ringing, setParams]);
}
