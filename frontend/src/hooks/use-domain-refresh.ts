"use client";

import { useEffect, useRef } from "react";

import { onDomainChange } from "@/lib/resource-domains";

/** Перечитывает данные экрана, когда другой экран (например, действие Leo) изменил домен. */
export function useDomainRefresh(domain: string, refresh: () => void) {
  const current = useRef(refresh);

  useEffect(() => {
    current.current = refresh;
  }, [refresh]);

  useEffect(() => onDomainChange(domain, () => current.current()), [domain]);
}
