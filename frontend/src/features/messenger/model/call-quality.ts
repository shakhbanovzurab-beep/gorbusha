const EVERY_MS = 4_000;
// Сервер закрывает звонок, о котором обе стороны молчат полторы минуты.
const ALIVE_EVERY_MS = 20_000;
const LOST_SHARE = 0.08;
const SLOW_SECONDS = 0.5;
// Один плохой замер — случайность, два подряд — слабая связь.
const BAD_IN_ROW = 2;

interface VoiceReport {
  fractionLost?: number;
  roundTripTime?: number;
}

/** По отчёту собеседника о нашем голосе: теряется заметная доля пакетов или они идут слишком долго. */
export const isPoor = (report: VoiceReport) =>
  (report.fractionLost ?? 0) > LOST_SHARE || (report.roundTripTime ?? 0) > SLOW_SECONDS;

/** Следить за качеством связи, пока идёт разговор; возвращает остановку. */
function watchQuality(connection: RTCPeerConnection, changed: (weak: boolean) => void): () => void {
  let bad = 0;
  const timer = window.setInterval(async () => {
    const stats = await connection.getStats().catch(() => null);
    if (stats === null) return;
    let poor = false;
    // RTCStatsReport перебирается, но в типах DOM элементы без вида: нужны только отчёты о голосе.
    for (const report of stats.values() as Iterable<VoiceReport & { type: string; kind?: string }>) {
      if (report.type === "remote-inbound-rtp" && report.kind === "audio") poor ||= isPoor(report);
    }
    bad = poor ? bad + 1 : 0;
    changed(bad >= BAD_IN_ROW);
  }, EVERY_MS);
  return () => window.clearInterval(timer);
}

/** Дела на всё время разговора: подтверждать серверу, что он идёт, и следить за связью. */
export function upkeep(
  connection: RTCPeerConnection,
  tell: { alive: () => void; weak: (isWeak: boolean) => void },
): () => void {
  const timer = window.setInterval(tell.alive, ALIVE_EVERY_MS);
  const stopWatching = watchQuality(connection, tell.weak);
  return () => {
    window.clearInterval(timer);
    stopWatching();
  };
}
