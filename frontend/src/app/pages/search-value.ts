/** Один параметр запроса строкой или undefined, если его нет. */
export const searchValue = (params: URLSearchParams, key: string) => params.get(key) ?? undefined;
