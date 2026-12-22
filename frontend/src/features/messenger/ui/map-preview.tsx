import { type GeoPoint, tilesAround } from "../domain/map-tiles";
import { CenteredPin } from "./map-pin";

const WIDTH = 256;
const HEIGHT = 144;
// Плотный экран берёт плитки следующего масштаба вдвое мельче: карта та же, но чёткая.
const SHARP = typeof window !== "undefined" && window.devicePixelRatio > 1;
const VIEW = { width: WIDTH, height: HEIGHT, zoom: SHARP ? 16 : 15, size: SHARP ? 128 : 256 };

/** Неподвижный кусок карты с меткой в середине. */
export function MapPreview({ point }: { point: GeoPoint }) {
  return (
    <span className="relative isolate block h-36 w-64 overflow-hidden bg-muted">
      <span className="map-tiles absolute inset-0">
        {tilesAround(point, VIEW).map((tile) => (
          <img
            key={tile.key}
            src={tile.url}
            alt=""
            width={VIEW.size}
            height={VIEW.size}
            loading="lazy"
            decoding="async"
            draggable={false}
            className="absolute max-w-none select-none"
            style={{ left: tile.left, top: tile.top }}
          />
        ))}
      </span>
      <CenteredPin />
    </span>
  );
}
