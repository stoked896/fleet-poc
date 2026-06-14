from httpx import AsyncClient

T0_MS = 1_750_000_000_000  # epoch milliseconds


def _reading(vehicle_id: str, ts_ms: int, **kw: object) -> dict[str, object]:
    base: dict[str, object] = {
        "vehicle_id": vehicle_id,
        "timestamp": ts_ms,
        "lat": 37.41,
        "lon": -122.08,
        "battery_pct": 78,
        "speed_mps": 1.2,
        "status": "moving",
        "error_codes": [],
        "zone_entered": None,
    }
    base.update(kw)
    return base


async def test_ingest_autocreates_vehicle(client: AsyncClient) -> None:
    # No live state yet.
    resp = await client.get("/api/telemetry/latest")
    assert resp.status_code == 200
    assert resp.json() == []

    # Ingest a reading for an unknown device -> 202, vehicle auto-created.
    resp = await client.post("/api/telemetry", json=_reading("v-12", T0_MS))
    assert resp.status_code == 202
    body = resp.json()
    assert body["timestamp"] == T0_MS
    vehicle_id = body["vehicle_id"]

    resp = await client.get("/api/vehicles")
    vehicles = resp.json()
    assert len(vehicles) == 1
    assert vehicles[0]["external_id"] == "v-12"
    assert vehicles[0]["id"] == vehicle_id

    # A second reading for the same device reuses the vehicle (no duplicate).
    resp = await client.post(
        "/api/telemetry", json=_reading("v-12", T0_MS + 1000, battery_pct=77)
    )
    assert resp.status_code == 202
    assert resp.json()["vehicle_id"] == vehicle_id

    resp = await client.get("/api/vehicles")
    assert len(resp.json()) == 1


async def test_latest_states_sort_param(client: AsyncClient) -> None:
    # Endpoint accepts the sort_by query param.
    resp = await client.get("/api/telemetry/latest", params={"sort_by": "external_id"})
    assert resp.status_code == 200
    resp = await client.get("/api/telemetry/latest", params={"sort_by": "last_ts"})
    assert resp.status_code == 200
    # Invalid value rejected by the enum.
    resp = await client.get("/api/telemetry/latest", params={"sort_by": "bogus"})
    assert resp.status_code == 422


async def test_zones_endpoint_empty(client: AsyncClient) -> None:
    resp = await client.get("/api/zones")
    assert resp.status_code == 200
    assert resp.json() == []
