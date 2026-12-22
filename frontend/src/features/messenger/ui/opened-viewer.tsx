import { lazyComponent } from "@/lib/lazy-component";

import type { OpenedItem } from "../domain/types";
import { MediaViewer } from "./media-viewer";

// Карта грузится, только когда её открыли.
const LocationViewer = lazyComponent(() => import("./location-viewer").then((module) => module.LocationViewer));

/** What was opened from a message, over the whole chat: a picture, a video or a place on the map. */
export function OpenedViewer({ item, onClose }: { item: OpenedItem | null; onClose: () => void }) {
  if (item?.kind === "location") return <LocationViewer place={item} onClose={onClose} />;
  return <MediaViewer media={item} onClose={onClose} />;
}
