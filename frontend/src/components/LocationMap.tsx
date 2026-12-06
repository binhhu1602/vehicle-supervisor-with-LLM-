import { useEffect, type ReactNode } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { CircleMarker, MapContainer, Marker, Popup, TileLayer, Tooltip, ZoomControl, useMap, useMapEvents } from "react-leaflet";
import type { LocationOut } from "../api/types";
import { DEFAULT_CENTER, DEFAULT_ZOOM, STATE_COLOR, boundsOf, locationState } from "../utils/map";

const CAMERA_GLYPH = '<path d="M17 10.5l4-2.5v8l-4-2.5V16a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h11a1 1 0 0 1 1 1z" fill="#fff"/>';
const DOT_GLYPH = '<circle cx="12" cy="12" r="4" fill="#fff"/>';

/** Teardrop pin (Google-Maps style) with a camera glyph when the location has a camera. */
function pinIcon(color: string, hasCamera: boolean, selected: boolean): L.DivIcon {
  const w = selected ? 40 : 30;
  const h = Math.round(w * 1.33);
  return L.divIcon({
    className: "",
    iconSize: [w, h],
    iconAnchor: [w / 2, h],
    tooltipAnchor: [0, -h],
    popupAnchor: [0, -h],
    html: `<svg width="${w}" height="${h}" viewBox="0 0 30 40" style="filter:drop-shadow(0 2px 2px rgba(0,0,0,.4))">
      <path d="M15 1C7.3 1 1 7.2 1 14.9 1 25.3 15 39 15 39s14-13.7 14-24.1C29 7.2 22.7 1 15 1z" fill="${color}"
        stroke="${selected ? "#000" : "#fff"}" stroke-width="2"/>
      <g transform="translate(3 3)">${hasCamera ? CAMERA_GLYPH : DOT_GLYPH}</g></svg>`,
  });
}

/** Fit the view to all locations once they first load. */
function FitOnLoad({ locations }: { locations: LocationOut[] }) {
  const map = useMap();
  const hasLocations = locations.length > 0;
  useEffect(() => {
    const bounds = boundsOf(locations);
    if (bounds) map.fitBounds(bounds, { padding: [60, 60], maxZoom: 16 });
    // only on first load: later refreshes must not move the user's view
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, hasLocations]);
  return null;
}

/** Fly to the selected location when it changes. */
function FollowSelection({ location }: { location: LocationOut | null }) {
  const map = useMap();
  const id = location?.id;
  useEffect(() => {
    if (location) map.flyTo([location.latitude, location.longitude], Math.max(map.getZoom(), 16), { duration: 0.6 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, id]);
  return null;
}

function MapClicks({ onClick }: { onClick?: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onClick?.(e.latlng.lat, e.latlng.lng) });
  return null;
}

export default function LocationMap({ locations, selectedId, onSelect, onMapClick, draft, popup, crosshair }: {
  locations: LocationOut[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onMapClick?: (lat: number, lng: number) => void;
  /** Position of a location being created/edited. */
  draft?: { latitude: number; longitude: number } | null;
  popup?: { latitude: number; longitude: number; content: ReactNode; onClose: () => void } | null;
  crosshair?: boolean;
}) {
  const selected = locations.find((l) => l.id === selectedId) ?? null;
  return (
    <MapContainer center={DEFAULT_CENTER} zoom={DEFAULT_ZOOM} scrollWheelZoom zoomControl={false}
      className={`h-full w-full ${crosshair ? "cursor-crosshair" : ""}`}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <ZoomControl position="bottomright" />
      <FitOnLoad locations={locations} />
      <FollowSelection location={selected} />
      <MapClicks onClick={onMapClick} />
      {locations.map((loc) => (
        <Marker key={loc.id} position={[loc.latitude, loc.longitude]}
          icon={pinIcon(STATE_COLOR[locationState(loc)], Boolean(loc.camera_id), loc.id === selectedId)}
          zIndexOffset={loc.id === selectedId ? 1000 : 0}
          eventHandlers={{ click: () => onSelect(loc.id) }}>
          <Tooltip direction="top">{loc.name}</Tooltip>
        </Marker>
      ))}
      {draft && (
        <CircleMarker center={[draft.latitude, draft.longitude]} radius={11}
          pathOptions={{ color: "#000", dashArray: "4 3", fillColor: "#facc15", fillOpacity: 0.9 }}>
          <Tooltip permanent direction="top" offset={[0, -10]}>Vị trí địa điểm</Tooltip>
        </CircleMarker>
      )}
      {popup && (
        <Popup position={[popup.latitude, popup.longitude]} eventHandlers={{ remove: popup.onClose }}>
          {popup.content}
        </Popup>
      )}
    </MapContainer>
  );
}
