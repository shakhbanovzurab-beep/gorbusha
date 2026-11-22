import type { FileManagerView } from "./files";

const APP_ROOT = "/app/file-manager";
const STORE_ROOT = "/store/file-manager";

/** The files tool lives in both panels; its links stay inside the panel the person is using. */
export const fileManagerRoot = (pathname: string) =>
  pathname === "/store" || pathname.startsWith("/store/") ? STORE_ROOT : APP_ROOT;

const withView = (path: string, view?: FileManagerView | null) => (view === "list" ? `${path}?view=list` : path);

export const rootHref = (view?: FileManagerView | null, base = APP_ROOT) => withView(base, view);

export const folderHref = (folderId: string, view?: FileManagerView | null, base = APP_ROOT) =>
  withView(`${base}/folders/${encodeURIComponent(folderId)}`, view);
