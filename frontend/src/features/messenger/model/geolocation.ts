import type { Place } from "../domain/map-tiles";

const TIMEOUT_MS = 12_000;

/** Где сейчас устройство; null — человек не разрешил или место не определилось. */
export function locate(): Promise<Place | null> {
  if (!("geolocation" in navigator)) return Promise.resolve(null);
  return new Promise((resolve) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: coords.latitude, lon: coords.longitude, accuracy: Math.round(coords.accuracy) }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: TIMEOUT_MS },
    );
  });
}
