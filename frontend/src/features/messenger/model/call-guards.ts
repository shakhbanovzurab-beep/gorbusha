/**
 * Пока идёт звонок: экран не гаснет — погасший экран усыпляет приложение и обрывает связь, — а случайное
 * закрытие вкладки переспрашивается. Возвращает снятие всех охран.
 */
export function guardCall(leaving: () => void): () => void {
  let lock: WakeLockSentinel | null = null;
  let over = false;

  const hold = async () => {
    // Браузер отпускает замок, когда вкладку скрыли; вернулась — берём снова.
    if (over || document.visibilityState !== "visible" || !("wakeLock" in navigator)) return;
    const taken = await navigator.wakeLock.request("screen").catch(() => null);
    if (over) void taken?.release();
    else lock = taken;
  };
  const ask = (event: BeforeUnloadEvent) => event.preventDefault();
  const visible = () => void hold();

  void hold();
  document.addEventListener("visibilitychange", visible);
  window.addEventListener("beforeunload", ask);
  window.addEventListener("pagehide", leaving);
  return () => {
    over = true;
    void lock?.release();
    document.removeEventListener("visibilitychange", visible);
    window.removeEventListener("beforeunload", ask);
    window.removeEventListener("pagehide", leaving);
  };
}
