import type { LocationOut } from "../api/types";

/** Map opens on central Hanoi when there are no locations yet. */
export const DEFAULT_CENTER: [number, number] = [21.0285, 105.8542];
export const DEFAULT_ZOOM = 13;

export type LocationState = "running" | "camera" | "idle";

/** running: the active run uses this location's camera · camera: camera preview only · idle: nothing live. */
export function locationState(location: Pick<LocationOut, "active_run_id" | "camera_running">): LocationState {
  if (location.active_run_id) return "running";
  if (location.camera_running) return "camera";
  return "idle";
}

export const STATE_LABEL: Record<LocationState, string> = {
  running: "Đang điều khiển",
  camera: "Camera đang bật",
  idle: "Không hoạt động",
};

export const STATE_COLOR: Record<LocationState, string> = {
  running: "#16a34a",
  camera: "#2563eb",
  idle: "#64748b",
};

/** [[south, west], [north, east]] covering every location, or null when there are none. */
export function boundsOf(locations: Pick<LocationOut, "latitude" | "longitude">[]): [[number, number], [number, number]] | null {
  if (!locations.length) return null;
  const lats = locations.map((l) => l.latitude);
  const lngs = locations.map((l) => l.longitude);
  return [[Math.min(...lats), Math.min(...lngs)], [Math.max(...lats), Math.max(...lngs)]];
}

/** Link to the Runs page with the new-run form pre-filled for this location. */
export function newRunLink(location: Pick<LocationOut, "scenario" | "camera_id">): string {
  const params = new URLSearchParams({ new: "1", scenario: location.scenario });
  if (location.camera_id) params.set("camera", location.camera_id);
  return `/runs?${params.toString()}`;
}

export function formatCoord(value: number): string {
  return value.toFixed(5);
}
