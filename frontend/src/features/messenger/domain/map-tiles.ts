/** Точка на земле. */
export interface GeoPoint {
  lat: number;
  lon: number;
}

/** Место, определённое устройством, и его точность в метрах. */
export interface Place extends GeoPoint {
  accuracy?: number;
}

/** Плитка карты и её место в окне, в пикселях от левого верхнего угла. */
export interface Tile {
  key: string;
  url: string;
  left: number;
  top: number;
}

/** Карта и её данные — OpenStreetMap; ссылка на лицензию обязательна и стоит под картой, а не на ней. */
export const TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
export const MAX_ZOOM = 19;

// Предел проекции Меркатора: полюса на карту не попадают.
const MAX_LATITUDE = 85.0511;
const SAME_PLACE_DEGREES = 0.00004;

const tileUrl = (zoom: number, x: number, y: number) =>
  TILE_URL.replace("{z}", String(zoom)).replace("{x}", String(x)).replace("{y}", String(y));

/** Плитки, которые закрывают окно с точкой в середине. */
export function tilesAround(
  { lat, lon }: GeoPoint,
  { zoom, width, height, size }: { zoom: number; width: number; height: number; size: number },
): Tile[] {
  const count = 2 ** zoom;
  const radians = (Math.max(-MAX_LATITUDE, Math.min(MAX_LATITUDE, lat)) * Math.PI) / 180;
  const left = ((lon + 180) / 360) * count * size - width / 2;
  const top = ((1 - Math.asinh(Math.tan(radians)) / Math.PI) / 2) * count * size - height / 2;
  const tiles: Tile[] = [];
  for (let y = Math.max(0, Math.floor(top / size)); y < Math.min(count, (top + height) / size); y += 1) {
    for (let x = Math.floor(left / size); x < (left + width) / size; x += 1) {
      // За 180-м меридианом карта продолжается с другого края.
      const url = tileUrl(zoom, ((x % count) + count) % count, y);
      tiles.push({ key: `${x}:${y}`, url, left: Math.round(x * size - left), top: Math.round(y * size - top) });
    }
  }
  return tiles;
}

/** Одно и то же место с точностью до нескольких метров: карта округляет середину до пикселя. */
export const samePlace = (one: GeoPoint, other: GeoPoint) =>
  Math.abs(one.lat - other.lat) < SAME_PLACE_DEGREES && Math.abs(one.lon - other.lon) < SAME_PLACE_DEGREES;

export const coordinates = ({ lat, lon }: GeoPoint) => `${lat.toFixed(5)}, ${lon.toFixed(5)}`;

/** Место в Яндекс Картах: там же строится маршрут. */
export const mapsLink = ({ lat, lon }: GeoPoint) => `https://yandex.ru/maps/?pt=${lon},${lat}&z=16&l=map`;
