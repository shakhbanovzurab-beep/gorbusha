import { Outlet } from "react-router";

import { FileManager } from "@/features/file-manager/ui/file-manager";

/** Files of the shop, loaded once for the folder pages; the shop panel does not gate the tool. */
export function Component() {
  return (
    <FileManager>
      <Outlet />
    </FileManager>
  );
}
