import { filesApi } from "../api/files-api";
import type { ShareLink } from "../domain/contract";

/** Makes a public link for one of the person's files; the dialog shows it without another read. */
export function createShareLink(fileId: string, password: string | null): Promise<ShareLink> {
  return filesApi.share(fileId, password);
}
