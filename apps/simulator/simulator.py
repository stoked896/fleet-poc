"""Device fleet simulator.

Simulates N devices each emitting telemetry at 1 Hz to the API's ingest endpoint.
Each device runs a small state machine that produces normal telemetry plus, at
configurable rates: anomalies (overspeed, fast battery drop, error codes, low battery
as the battery drains), faults (-> maintenance), and zone-entered events.

All config comes from the environment (see the docker-compose `simulator` service):
  API_URL, SIMULATOR_DEVICE_COUNT, SIMULATOR_INTERVAL_SECONDS, SIMULATOR_SEED,
  SIMULATOR_ANOMALY_PROB, SIMULATOR_FAULT_PROB, SIMULATOR_ZONE_PROB
"""

import asyncio
import os
import random
import time

import httpx

API_URL = os.environ.get("API_URL", "http://api:8000")
DEVICE_COUNT = int(os.environ.get("SIMULATOR_DEVICE_COUNT", "5"))
INTERVAL = float(os.environ.get("SIMULATOR_INTERVAL_SECONDS", "1.0"))
P_ANOMALY = float(os.environ.get("SIMULATOR_ANOMALY_PROB", "0.05"))
P_FAULT = float(os.environ.get("SIMULATOR_FAULT_PROB", "0.01"))
P_ZONE = float(os.environ.get("SIMULATOR_ZONE_PROB", "0.1"))
_SEED = os.environ.get("SIMULATOR_SEED")

BASE_LAT, BASE_LON = 37.41, -122.08

# Mirrors app.modules.zones.use_cases.ZONE_NAMES; only used if GET /api/zones fails.
FALLBACK_ZONES = (
    "inbound_dock_a",
    "inbound_dock_b",
    "receiving_staging",
    "aisle_a",
    "aisle_b",
    "aisle_c",
    "high_bay_1",
    "high_bay_2",
    "bulk_storage",
    "pick_zone_1",
    "pick_zone_2",
    "pack_station",
    "sort_belt",
    "outbound_dock_a",
    "outbound_dock_b",
    "shipping_staging",
    "charging_bay_1",
    "charging_bay_2",
    "charging_bay_3",
    "maintenance_bay",
)

ERROR_CODES = ("E_SENSOR", "E_TEMP", "E_COMM", "E_MOTOR")


class Device:
    def __init__(self, idx: int, zones: list[str]) -> None:
        self.external_id = f"sim-{idx:03d}"
        self.zones = zones
        self.battery = random.uniform(60.0, 100.0)
        self.lat = BASE_LAT + random.uniform(-0.01, 0.01)
        self.lon = BASE_LON + random.uniform(-0.01, 0.01)
        self.status = "idle"
        self.fault_ticks = 0

    def step(self) -> dict:
        speed = 0.0
        error_codes: list[str] = []
        zone_entered: str | None = None

        # --- fault lifecycle ---
        if self.status == "faulted":
            self.fault_ticks -= 1
            if self.fault_ticks > 0:
                return self._reading(0.0, "faulted", ["E_MOTOR"])
            self.status = "idle"  # recovered -> closes maintenance backend-side
        elif random.random() < P_FAULT:
            self.status = "faulted"
            self.fault_ticks = random.randint(3, 8)
            return self._reading(0.0, "faulted", ["E_MOTOR"])

        # --- charging when low ---
        if self.battery < 15.0 and self.status != "charging":
            self.status = "charging"
        if self.status == "charging":
            self.battery = min(100.0, self.battery + random.uniform(2.0, 5.0))
            if self.battery >= 95.0:
                self.status = "idle"
            return self._reading(0.0, "charging")

        # --- normal moving / idle ---
        if random.random() < 0.8:
            self.status = "moving"
            speed = random.uniform(0.5, 3.0)
            self.lat += random.uniform(-1e-4, 1e-4)
            self.lon += random.uniform(-1e-4, 1e-4)
        else:
            self.status = "idle"

        drain = random.uniform(0.1, 0.6)

        # --- inject an anomaly ---
        if random.random() < P_ANOMALY:
            kind = random.choice(("overspeed", "battery_drop", "error_code"))
            if kind == "overspeed":
                self.status = "moving"
                speed = random.uniform(9.0, 14.0)
            elif kind == "battery_drop":
                drain = random.uniform(5.0, 12.0)
            else:
                error_codes = [random.choice(ERROR_CODES)]

        self.battery = max(0.0, self.battery - drain)

        # --- occasionally enter a zone ---
        if self.zones and random.random() < P_ZONE:
            zone_entered = random.choice(self.zones)

        return self._reading(speed, self.status, error_codes, zone_entered)

    def _reading(
        self,
        speed_mps: float,
        status: str,
        error_codes: list[str] | None = None,
        zone_entered: str | None = None,
    ) -> dict:
        return {
            "vehicle_id": self.external_id,
            "timestamp": int(time.time() * 1000),  # epoch milliseconds
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "battery_pct": int(self.battery),
            "speed_mps": round(speed_mps, 2),
            "status": status,
            "error_codes": error_codes or [],
            "zone_entered": zone_entered,
        }


async def _wait_for_api(client: httpx.AsyncClient) -> None:
    for _ in range(60):
        try:
            resp = await client.get(f"{API_URL}/health")
            if resp.status_code == 200:
                return
        except httpx.HTTPError:
            pass
        await asyncio.sleep(1.0)
    raise SystemExit(f"API not reachable at {API_URL}")


async def _fetch_zones(client: httpx.AsyncClient) -> list[str]:
    try:
        resp = await client.get(f"{API_URL}/api/zones")
        resp.raise_for_status()
        names = [z["name"] for z in resp.json()]
        if names:
            return names
    except httpx.HTTPError:
        pass
    return list(FALLBACK_ZONES)


async def _post(client: httpx.AsyncClient, reading: dict) -> None:
    try:
        await client.post(f"{API_URL}/api/telemetry", json=reading)
    except httpx.HTTPError as exc:
        print(f"post failed for {reading['vehicle_id']}: {exc}", flush=True)


async def main() -> None:
    if _SEED is not None:
        random.seed(int(_SEED))
    async with httpx.AsyncClient(timeout=5.0) as client:
        await _wait_for_api(client)
        zones = await _fetch_zones(client)
        devices = [Device(i, zones) for i in range(1, DEVICE_COUNT + 1)]
        print(
            f"Simulating {len(devices)} devices at {1 / INTERVAL:.1f} Hz -> {API_URL} "
            f"({len(zones)} zones)",
            flush=True,
        )
        tick = 0
        while True:
            start = time.monotonic()
            await asyncio.gather(*(_post(client, d.step()) for d in devices))
            tick += 1
            if tick % 30 == 0:
                print(f"tick {tick}: {len(devices)} readings/s", flush=True)
            await asyncio.sleep(max(0.0, INTERVAL - (time.monotonic() - start)))


if __name__ == "__main__":
    asyncio.run(main())
