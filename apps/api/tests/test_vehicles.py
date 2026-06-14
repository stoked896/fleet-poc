from httpx import AsyncClient


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_vehicle_crud(client: AsyncClient) -> None:
    # empty list
    resp = await client.get("/api/vehicles")
    assert resp.status_code == 200
    assert resp.json() == []

    # create
    resp = await client.post("/api/vehicles", json={"model": "Tesla Model 3"})
    assert resp.status_code == 201
    created = resp.json()
    assert created["model"] == "Tesla Model 3"
    assert "id" in created
    vehicle_id = created["id"]

    # list shows it
    resp = await client.get("/api/vehicles")
    assert len(resp.json()) == 1

    # get one
    resp = await client.get(f"/api/vehicles/{vehicle_id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == vehicle_id

    # update
    resp = await client.patch(f"/api/vehicles/{vehicle_id}", json={"model": "Tesla Model Y"})
    assert resp.status_code == 200
    assert resp.json()["model"] == "Tesla Model Y"

    # delete
    resp = await client.delete(f"/api/vehicles/{vehicle_id}")
    assert resp.status_code == 204

    # gone
    resp = await client.get(f"/api/vehicles/{vehicle_id}")
    assert resp.status_code == 404
