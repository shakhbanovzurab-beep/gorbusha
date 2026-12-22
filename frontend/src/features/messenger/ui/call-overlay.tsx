import { useEffect } from "react";

import { usePathname } from "@/lib/navigation";

import { inMessenger } from "../domain/call-surface";
import { startRingback, startRinging } from "../model/call-ring";
import { useCallStore } from "../model/call-state";
import { CallSound } from "./call-media";
import { CallPill } from "./call-pill";
import { CallScreen } from "./call-screen";
import { IncomingCallNotice } from "./incoming-call-notice";

const minimize = () => useCallStore.setState({ minimized: true });
const expand = () => useCallStore.setState({ minimized: false });

/**
 * Поверхность звонка. Вне «Сообщений» входящий — небольшая карточка сверху, как системная; экран на всю
 * страницу появляется, когда человек ответил.
 */
export function CallOverlay() {
  const pathname = usePathname();
  const status = useCallStore((state) => state.status);
  const callId = useCallStore((state) => state.callId);
  const minimized = useCallStore((state) => state.minimized);

  useEffect(() => {
    if (status === "incoming" && callId) return startRinging(callId);
    if (status === "outgoing") return startRingback();
  }, [status, callId]);

  if (status === "incoming" && !inMessenger(pathname)) return <IncomingCallNotice />;
  return (
    <>
      <CallSound />
      {minimized ? <CallPill onExpand={expand} /> : <CallScreen onMinimize={minimize} />}
    </>
  );
}
