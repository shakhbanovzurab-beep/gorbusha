/**
 * PWA lifecycle of the tab: install prompt, service worker update and online state.
 * The store stays outside React so listeners are registered before the first render.
 */
export interface PwaState {
  canInstall: boolean;
  iosInstallable: boolean;
  installed: boolean;
  installDismissed: boolean;
  updateAvailable: boolean;
  offline: boolean;
}

interface InstallPromptEvent extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

const DISMISS_KEY = "gorbusha:pwa-install-dismissed";

function standalone(): boolean {
  if (typeof window === "undefined") return false;
  const nav = navigator as Navigator & { standalone?: boolean };
  return window.matchMedia("(display-mode: standalone)").matches || nav.standalone === true;
}

function iosDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  const macTouch = navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1;
  return /iPad|iPhone|iPod/.test(navigator.userAgent) || macTouch;
}

function dismissed(): boolean {
  try {
    return window.localStorage.getItem(DISMISS_KEY) !== null;
  } catch {
    return false;
  }
}

const INITIAL: PwaState = {
  canInstall: false,
  iosInstallable: false,
  installed: false,
  installDismissed: false,
  updateAvailable: false,
  offline: false,
};

let state: PwaState = INITIAL;
let started = false;
let deferredPrompt: InstallPromptEvent | null = null;
let waitingWorker: ServiceWorker | null = null;
let reloading = false;
const listeners = new Set<() => void>();

function change(patch: Partial<PwaState>): void {
  state = { ...state, ...patch };
  for (const listener of listeners) listener();
}

export function pwaSnapshot(): PwaState {
  return state;
}

export function subscribePwa(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Start listening for installability, connectivity and service-worker updates. */
export function startPwa(): void {
  if (started || typeof window === "undefined") return;
  started = true;
  change({
    iosInstallable: iosDevice() && !standalone(),
    installed: standalone(),
    installDismissed: dismissed(),
    offline: !navigator.onLine,
  });
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredPrompt = event as InstallPromptEvent;
    change({ canInstall: true });
  });
  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    change({ canInstall: false, installed: true });
  });
  window.addEventListener("offline", () => change({ offline: true }));
  window.addEventListener("online", () => change({ offline: false }));
  if (import.meta.env.PROD && "serviceWorker" in navigator) void registerWorker();
}

async function registerWorker(): Promise<void> {
  try {
    const base = import.meta.env.BASE_URL.endsWith("/") ? import.meta.env.BASE_URL : `${import.meta.env.BASE_URL}/`;
    const registration = await navigator.serviceWorker.register(`${base}sw.js`, {
      scope: "/",
      updateViaCache: "none",
    });
    const offer = () => {
      if (!registration.waiting || !navigator.serviceWorker.controller) return;
      waitingWorker = registration.waiting;
      change({ updateAvailable: true });
    };
    offer();
    registration.addEventListener("updatefound", () => {
      const installing = registration.installing;
      if (!installing) return;
      installing.addEventListener("statechange", () => {
        if (installing.state === "installed" && navigator.serviceWorker.controller) {
          waitingWorker = registration.waiting ?? installing;
          change({ updateAvailable: true });
        }
      });
    });
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!reloading) return;
      reloading = false;
      window.location.reload();
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") void registration.update().catch(() => undefined);
    });
  } catch {
    // Без service worker приложение работает как обычный кабинет; ошибку не показываем.
  }
}

export async function installPwa(): Promise<"accepted" | "dismissed" | "unavailable"> {
  if (deferredPrompt === null) return "unavailable";
  const prompt = deferredPrompt;
  deferredPrompt = null;
  try {
    await prompt.prompt();
    const choice = await prompt.userChoice;
    change({ canInstall: false, installed: choice.outcome === "accepted" || state.installed });
    return choice.outcome;
  } catch {
    change({ canInstall: false });
    return "dismissed";
  }
}

export function dismissPwaInstall(): void {
  try {
    window.localStorage.setItem(DISMISS_KEY, new Date().toISOString());
  } catch {
    // Приватный режим может запрещать localStorage: скрываем баннер до конца вкладки.
  }
  change({ installDismissed: true });
}

export function applyPwaUpdate(): void {
  if (waitingWorker === null) {
    window.location.reload();
    return;
  }
  reloading = true;
  waitingWorker.postMessage({ type: "SKIP_WAITING" });
  window.setTimeout(() => {
    if (reloading) window.location.reload();
  }, 1500);
}
