import type {HotelMap, RobotSummary} from './types';

const API_BASE = (
  import.meta.env.VITE_API_BASE ??
  `http://${window.location.hostname}:8000`
).replace(/\/$/, '');

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(
      `${init?.method ?? 'GET'} ${url} failed: ${response.status}${
        detail ? ` ${detail}` : ''
      }`,
    );
  }
  return response.json() as Promise<T>;
}

export async function fetchHotelMap(): Promise<HotelMap> {
  return requestJson<HotelMap>(`${API_BASE}/api/map`);
}

export async function fetchRobots(): Promise<RobotSummary[]> {
  return requestJson<RobotSummary[]>(`${API_BASE}/api/robots`);
}

export async function navigateRobot(
  serialNumber: string,
  destination: string,
): Promise<void> {
  await requestJson(`${API_BASE}/api/robots/${serialNumber}/navigate`, {
    method: 'POST',
    headers: {'content-type': 'application/json'},
    body: JSON.stringify({destination}),
  });
}
