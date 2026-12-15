import { useEffect, useState } from "react";

import { isRouteErrorResponse, useRouteError } from "react-router";

import { isStaleChunkError, mayReloadForNewBuild, reloadForNewBuild } from "../stale-chunk-reload";
import { NotFoundPage } from "./not-found-page";
import { RootError } from "./root-error";

/**
 * Что страница показывает вместо себя: «не найдено» для 404 (неизвестный адрес или id), иначе страницу сбоя.
 * Кусок прошлой сборки, которого уже нет после релиза, — не сбой: вкладка один раз перезагружается на новую сборку.
 */
export function RouteError() {
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />;
  if (isStaleChunkError(error)) return <StaleBuild />;
  return <RootError />;
}

function StaleBuild() {
  // Решение принимается один раз при появлении: перезагрузка — в эффекте, а без неё — обычная страница сбоя.
  const [reloading] = useState(mayReloadForNewBuild);
  useEffect(() => {
    if (reloading) reloadForNewBuild();
  }, [reloading]);
  return reloading ? null : <RootError />;
}
