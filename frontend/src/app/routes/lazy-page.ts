import type { LoaderFunction, LoaderFunctionArgs, RouteObject } from "react-router";

/**
 * Маршрут, модуль которого (`Component`, и `loader`, если есть) — отдельный чанк, загружаемый при первом
 * посещении. Таблицы маршрутов импортируют модули страниц по пути, поэтому чанки остаются постраничными.
 */
export const page = (load: () => Promise<object>): Pick<RouteObject, "lazy"> => ({ lazy: load });

type LoaderModule = { loader: LoaderFunction };
type ComponentModule = { Component: NonNullable<RouteObject["Component"]> };

/**
 * Страница с данными: модуль loader-а и модуль компонента — отдельные чанки, и роутер загружает их
 * параллельно, так что запрос данных не ждёт кода страницы. Охрана маршрута выполняется первым делом:
 * статический `loader` у маршрута заставил бы роутер молча игнорировать ленивый загрузчик данных.
 */
export const pageWithData = (
  loadLoader: () => Promise<LoaderModule>,
  loadComponent: () => Promise<ComponentModule>,
  guard?: LoaderFunction,
): Pick<RouteObject, "lazy"> => ({
  lazy: {
    loader: async () => {
      const loader = (await loadLoader()).loader;
      if (guard === undefined) return loader;
      return async (args: LoaderFunctionArgs) => {
        const result = await guard(args);
        if (result !== null && result !== undefined) return result;
        return loader(args);
      };
    },
    Component: async () => (await loadComponent()).Component,
  },
});
