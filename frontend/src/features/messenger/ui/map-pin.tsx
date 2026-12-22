import { MapPin as PinIcon } from "lucide-react";

/** Метка на карте; её остриё — нижняя середина. */
export function MapPin() {
  return (
    <PinIcon
      className="block size-9 fill-primary stroke-[1.5] stroke-primary-foreground drop-shadow-md"
      aria-hidden="true"
    />
  );
}

/** Метка, которая стоит в середине карты и не двигается вместе с ней. */
export function CenteredPin() {
  return (
    <span className="pointer-events-none absolute top-1/2 left-1/2 z-[500] -translate-x-1/2 -translate-y-[92%]">
      <MapPin />
    </span>
  );
}
