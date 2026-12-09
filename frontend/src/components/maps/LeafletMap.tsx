import { useEffect } from 'react';
import L from 'leaflet';
import { MapContainer, Marker, Popup, TileLayer, useMap, useMapEvents } from 'react-leaflet';

const DEFAULT_CENTER: [number, number] = [41.2995, 69.2401];

function createPinIcon(color: string, label: string): L.DivIcon {
  return L.divIcon({
    className: 'issiqina-map-pin',
    html: `<div style="display:flex;align-items:center;justify-content:center;width:32px;height:32px;border-radius:9999px;background:${color};color:#fff;font-weight:700;font-size:12px;border:2px solid #fff;box-shadow:0 3px 10px rgba(0,0,0,0.35);">${label}</div>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
}

const ICONS = {
  customer: createPinIcon('#ea580c', 'M'),
  restaurant: createPinIcon('#1c140f', 'R'),
  courier: createPinIcon('#15803d', 'K'),
};

export interface MapMarkerItem {
  id: string;
  lat: number;
  lng: number;
  role: 'customer' | 'restaurant' | 'courier';
  popup?: string;
}

interface LeafletMapProps {
  center?: [number, number];
  zoom?: number;
  markers?: MapMarkerItem[];
  onPick?: (lat: number, lng: number) => void;
  heightClass?: string;
}

function ClickHandler({ onPick }: { onPick?: (lat: number, lng: number) => void }) {
  useMapEvents({
    click(event) {
      if (onPick) {
        onPick(
          Number(event.latlng.lat.toFixed(6)),
          Number(event.latlng.lng.toFixed(6)),
        );
      }
    },
  });
  return null;
}

function RecenterHelper({ markers }: { markers: MapMarkerItem[] }) {
  const map = useMap();

  useEffect(() => {
    if (markers.length === 1) {
      map.setView([markers[0].lat, markers[0].lng], map.getZoom());
    } else if (markers.length > 1) {
      const bounds = L.latLngBounds(markers.map((m) => [m.lat, m.lng] as [number, number]));
      map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
    }
  }, [map, markers]);

  return null;
}

export function LeafletMap({
  center = DEFAULT_CENTER,
  zoom = 13,
  markers = [],
  onPick,
  heightClass = 'h-72',
}: LeafletMapProps) {
  const initialCenter: [number, number] =
    markers.length > 0 ? [markers[0].lat, markers[0].lng] : center;

  return (
    <div
      className={`w-full overflow-hidden rounded-2xl border border-[var(--border-subtle)] ${heightClass}`}
    >
      <MapContainer
        center={initialCenter}
        zoom={zoom}
        scrollWheelZoom
        className="h-full w-full"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <ClickHandler onPick={onPick} />
        <RecenterHelper markers={markers} />
        {markers.map((marker) => (
          <Marker
            key={marker.id}
            position={[marker.lat, marker.lng]}
            icon={ICONS[marker.role]}
          >
            {marker.popup && <Popup>{marker.popup}</Popup>}
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}
