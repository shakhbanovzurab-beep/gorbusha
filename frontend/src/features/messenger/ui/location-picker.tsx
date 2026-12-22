import { useEffect, useEffectEvent, useRef, useState } from "react";

import { LocateFixed } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Spinner } from "@/components/ui/spinner";

import { coordinates, type GeoPoint, type Place, samePlace } from "../domain/map-tiles";
import { locate } from "../model/geolocation";
import { type MapHandle, MapView } from "./map-view";

// Пока место неизвестно, карта показывает Москву целиком: до нужной улицы её двигают сами.
const MOSCOW: GeoPoint = { lat: 55.7522, lon: 37.6156 };
const CITY_ZOOM = 10;
const STREET_ZOOM = 16;

type Search = "running" | "found" | "failed";

function hintOf(chosen: Place | null, mine: boolean, search: Search): string {
  if (chosen && mine) return `Вы здесь${chosen.accuracy ? ` · ±${chosen.accuracy} м` : ""}`;
  if (chosen) return `Выбранная точка · ${coordinates(chosen)}`;
  if (search === "failed") return "Место не определилось — выберите точку на карте";
  return "Определяем, где вы…";
}

/** Выбор места: своё определяется само, другое — сдвигом карты под меткой или нажатием на неё. */
export function LocationPicker({ onClose, onSend }: { onClose: () => void; onSend: (place: Place) => void }) {
  const map = useRef<MapHandle>(null);
  const [search, setSearch] = useState<Search>("running");
  const [mine, setMine] = useState<Place | null>(null);
  const [point, setPoint] = useState<GeoPoint | null>(null);

  const here = point !== null && mine !== null && samePlace(point, mine);
  const chosen: Place | null = here ? mine : point;

  const show = (place: Place) => {
    setMine(place);
    setPoint(place);
    map.current?.moveTo(place, STREET_ZOOM);
  };
  const found = useEffectEvent((place: Place | null) => {
    setSearch(place ? "found" : "failed");
    if (!place) return;
    // Человек уже выбирает точку сам: карта из-под рук не уезжает.
    if (point === null) show(place);
    else setMine(place);
  });

  useEffect(() => {
    let open = true;
    void locate().then((place) => {
      if (open) found(place);
    });
    return () => {
      open = false;
    };
  }, []);

  const goToMine = async () => {
    setSearch("running");
    const place = await locate();
    setSearch(place ? "found" : "failed");
    if (place) show(place);
  };

  return (
    <Dialog open onOpenChange={(open) => (open ? undefined : onClose())}>
      <DialogContent className="grid-cols-[minmax(0,1fr)] sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Отправить геопозицию</DialogTitle>
          <DialogDescription>Подвиньте карту под метку или нажмите на нужное место</DialogDescription>
        </DialogHeader>
        <MapView
          ref={map}
          start={MOSCOW}
          zoom={CITY_ZOOM}
          pin="center"
          label="Карта для выбора места"
          onMoved={(center) => {
            // Масштаб вокруг начальной середины — ещё не выбор места.
            if (point !== null || !samePlace(center, MOSCOW)) setPoint(center);
          }}
        >
          <Button
            type="button"
            variant="secondary"
            size="icon"
            className="mt-2 shadow-sm ring-1 ring-border"
            disabled={search === "running"}
            onClick={() => void goToMine()}
            aria-label="Моё местоположение"
            title="Моё местоположение"
          >
            {search === "running" ? <Spinner /> : <LocateFixed aria-hidden="true" />}
          </Button>
        </MapView>
        <DialogFooter className="flex-col items-center sm:justify-between">
          <p
            className="min-w-0 text-balance text-center text-muted-foreground tabular-nums sm:text-start"
            role="status"
          >
            {hintOf(chosen, here, search)}
          </p>
          <Button
            type="button"
            className="w-full sm:w-auto"
            disabled={chosen === null}
            onClick={() => chosen && onSend(chosen)}
          >
            Отправить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
