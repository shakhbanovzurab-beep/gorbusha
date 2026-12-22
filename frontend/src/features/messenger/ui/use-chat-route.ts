import { useEffect, useEffectEvent, useRef, useState } from "react";

import { usePathname, useRouter, useSearchParams } from "@/lib/navigation";

import { useMessengerStore } from "../model/store";

/**
 * Открытая беседа живёт в адресе (`?chat=`): её можно обновить, переслать ссылкой и закрыть кнопкой «Назад»
 * телефона. В адресе бывает и id аккаунта собеседника — тогда он заменяется на id беседы.
 */
export function useChatRoute() {
  const router = useRouter();
  const pathname = usePathname();
  const requested = useSearchParams().get("chat");
  const ready = useMessengerStore((state) => state.status === "ready");
  const open = useMessengerStore((state) => state.open);
  const leave = useMessengerStore((state) => state.leave);
  const [missing, setMissing] = useState<string | null>(null);
  // Список лежит в истории под беседой, только если беседу открыли из него.
  const listBelow = useRef(false);

  useEffect(() => {
    if (requested !== null) return;
    listBelow.current = false;
    leave();
  }, [requested, leave]);
  useEffect(() => leave, [leave]);

  const correct = useEffectEvent((id: string) => router.replace(`${pathname}?chat=${id}`, { scroll: false }));
  useEffect(() => {
    if (!ready || requested === null) return;
    let current = true;
    void open(requested).then((id) => {
      if (!current) return;
      if (id === null) setMissing(requested);
      else if (id !== requested) correct(id);
    });
    return () => {
      current = false;
    };
  }, [ready, requested, open]);

  return {
    requested,
    missing: requested !== null && missing === requested,
    select: (id: string) => {
      if (id === requested) return;
      if (requested === null) {
        listBelow.current = true;
        router.push(`${pathname}?chat=${id}`, { scroll: false });
      } else router.replace(`${pathname}?chat=${id}`, { scroll: false });
    },
    close: () => {
      if (listBelow.current) router.back();
      else router.replace(pathname, { scroll: false });
    },
  };
}
