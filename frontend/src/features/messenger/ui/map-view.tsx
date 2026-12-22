import "leaflet/dist/leaflet.css";

import { type ReactNode, type Ref, useEffect, useEffectEvent, useImperativeHandle, useRef, useState } from "react";

import L from "leaflet";
import { Minus, Plus } from "lucide-react";
import { createPortal } from "react-dom";

import { Button } from "@/components/ui/button";
import { prefersReducedMotion } from "@/lib/motion-preference";

import { type GeoPoint, MAX_ZOOM, TILE_URL } from "../domain/map-tiles";
import { CenteredPin, MapPin } from "./map-pin";

export interface MapHandle {
  moveTo: (point: GeoPoint, zoom: number) => void;
}

const LICENCE = "https://www.openstreetmap.org/copyright";

/**
 * Живая карта: двигается мышью, пальцем и стрелками. Масштаб меняется вокруг середины, поэтому метка в ней
 * остаётся на своём месте. На самой карте нет чужих надписей: источник данных назван строкой под ней.
 */
export function MapView({
  ref,
  start,
  zoom,
  pin,
  label,
  onMoved,
  children,
}: {
  ref?: Ref<MapHandle>;
  /** Середина при открытии; дальше карту двигают человек и `moveTo`. */
  start: GeoPoint;
  zoom: number;
  /** `center` — метка стоит в середине, карту двигают под ней; `start` — метка держится за место. */
  pin: "center" | "start";
  label: string;
  /** Карта остановилась: её новая середина. */
  onMoved?: (center: GeoPoint) => void;
  /** Кнопки поверх карты, под масштабом. */
  children?: ReactNode;
}) {
  const host = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const [anchor] = useState(() => document.createElement("div"));
  const moved = useEffectEvent((center: L.LatLng) => {
    const { lat, lng } = center.wrap();
    onMoved?.({ lat, lon: lng });
  });
  const create = useEffectEvent((element: HTMLDivElement) => {
    const animated = !prefersReducedMotion();
    const view = L.map(element, {
      center: [start.lat, start.lon],
      zoom,
      maxZoom: MAX_ZOOM,
      minZoom: 3,
      zoomControl: false,
      attributionControl: false,
      scrollWheelZoom: "center",
      doubleClickZoom: "center",
      touchZoom: "center",
      inertia: animated,
      zoomAnimation: animated,
      fadeAnimation: animated,
    });
    L.tileLayer(TILE_URL, { maxZoom: MAX_ZOOM, detectRetina: true }).addTo(view);
    if (pin === "start") {
      const icon = L.divIcon({ html: anchor, className: "", iconSize: [36, 36], iconAnchor: [18, 33] });
      L.marker([start.lat, start.lon], { icon, interactive: false, keyboard: false }).addTo(view);
    }
    return view;
  });

  useEffect(() => {
    if (!host.current) return;
    const view = create(host.current);
    map.current = view;
    // Новый размер окна сдвигает середину на доли пикселя: это не движение карты.
    let resizing = false;
    const stopped = () => {
      if (!resizing) moved(view.getCenter());
    };
    const pressed = (event: L.LeafletMouseEvent) => view.panTo(event.latlng);
    view.on("moveend", stopped);
    view.on("click", pressed);
    const resized = new ResizeObserver(() => {
      resizing = true;
      view.invalidateSize({ animate: false });
      resizing = false;
    });
    resized.observe(host.current);
    return () => {
      resized.disconnect();
      view.off("moveend", stopped);
      view.off("click", pressed);
      view.remove();
      map.current = null;
    };
  }, []);

  useImperativeHandle(
    ref,
    () => ({
      moveTo: (point, nextZoom) =>
        map.current?.setView([point.lat, point.lon], nextZoom, { animate: !prefersReducedMotion() }),
    }),
    [],
  );

  return (
    <div>
      <div className="relative isolate h-[min(24rem,52dvh)] overflow-hidden rounded-lg border">
        <section ref={host} aria-label={label} className="map-view size-full" />
        {pin === "center" ? <CenteredPin /> : createPortal(<MapPin />, anchor)}
        <div className="absolute end-2 top-2 z-[500] flex flex-col gap-1">
          <Button
            type="button"
            variant="secondary"
            size="icon"
            className="shadow-sm ring-1 ring-border"
            onClick={() => map.current?.zoomIn()}
            aria-label="Приблизить"
          >
            <Plus aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="secondary"
            size="icon"
            className="shadow-sm ring-1 ring-border"
            onClick={() => map.current?.zoomOut()}
            aria-label="Отдалить"
          >
            <Minus aria-hidden="true" />
          </Button>
          {children}
        </div>
      </div>
      <a
        href={LICENCE}
        target="_blank"
        rel="noreferrer"
        className="mt-1 block text-end text-[10px] text-muted-foreground/70 hover:text-foreground"
      >
        © OpenStreetMap
      </a>
    </div>
  );
}
