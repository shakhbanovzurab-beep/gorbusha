import { useRef } from "react";

import { ExternalLink, LocateFixed } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

import { coordinates, mapsLink, type Place } from "../domain/map-tiles";
import { type MapHandle, MapView } from "./map-view";

const ZOOM = 16;

/** Полученное место на живой карте. */
export function LocationViewer({ place, onClose }: { place: Place; onClose: () => void }) {
  const map = useRef<MapHandle>(null);
  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="grid-cols-[minmax(0,1fr)] sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Геопозиция</DialogTitle>
          <DialogDescription className="tabular-nums">
            {coordinates(place)}
            {place.accuracy ? ` · ±${place.accuracy} м` : ""}
          </DialogDescription>
        </DialogHeader>
        <MapView ref={map} start={place} zoom={ZOOM} pin="start" label="Карта с меткой" />
        <div className="flex flex-wrap justify-end gap-2">
          <Button type="button" variant="outline" onClick={() => map.current?.moveTo(place, ZOOM)}>
            <LocateFixed aria-hidden="true" />К метке
          </Button>
          <Button asChild>
            <a href={mapsLink(place)} target="_blank" rel="noreferrer">
              <ExternalLink aria-hidden="true" />
              Открыть в Яндекс Картах
            </a>
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
