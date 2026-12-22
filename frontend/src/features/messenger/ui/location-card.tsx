import { coordinates, type Place } from "../domain/map-tiles";
import { MapPreview } from "./map-preview";

/** Место в переписке: кусок карты в цветах темы; нажатие открывает живую карту. */
export function LocationCard({ place, onOpen }: { place: Place; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-label={`Геопозиция ${coordinates(place)}. Открыть карту`}
      className="block w-64 overflow-hidden rounded-xl bg-card text-start text-foreground ring-1 ring-border transition-opacity hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
    >
      <MapPreview point={place} />
      <span className="block px-3 py-2">
        <span className="block font-medium text-sm">Геопозиция</span>
        <span className="block truncate text-muted-foreground text-xs tabular-nums">
          {coordinates(place)}
          {place.accuracy ? ` · ±${place.accuracy} м` : ""}
        </span>
      </span>
    </button>
  );
}
