import { MapPin } from "lucide-react";

/** A point on the map: an OpenStreetMap preview and a link to open the place in a new tab. */
export function LocationCard({ lat, lon, accuracy }: { lat: number; lon: number; accuracy?: number }) {
  const delta = 0.008;
  const bbox = `${lon - delta},${lat - delta / 1.4},${lon + delta},${lat + delta / 1.4}`;
  const link = `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=15/${lat}/${lon}`;

  return (
    <div className="w-64 overflow-hidden rounded-xl border bg-card text-foreground">
      <iframe
        title="Карта"
        src={`https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${lat},${lon}`}
        sandbox="allow-scripts"
        className="pointer-events-none h-32 w-full border-0"
        loading="lazy"
      />
      <a
        href={link}
        target="_blank"
        rel="noreferrer"
        className="flex items-center gap-2.5 p-2.5 transition-colors hover:bg-muted/50"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted">
          <MapPin className="size-4" />
        </span>
        <span className="min-w-0">
          <span className="block font-medium text-sm">Геопозиция</span>
          <span className="block truncate text-muted-foreground text-xs tabular-nums">
            {lat.toFixed(5)}, {lon.toFixed(5)}
            {accuracy ? ` · ±${accuracy} м` : ""}
          </span>
        </span>
      </a>
    </div>
  );
}
