from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rejects_bad_rows_and_keeps_good_ones(client):
    content = (FIXTURES / "bad-inventory.csv").read_bytes()
    response = client.post(
        "/api/v1/imports/inventory",
        headers={"X-Tenant": "larkfield"},
        files={"file": ("bad-inventory.csv", content, "text/csv")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] == 1
    assert body["rejected"] == 3
    rejects = client.get(
        f"/api/v1/imports/{body['id']}/rejects",
        headers={"X-Tenant": "larkfield"},
    )
    assert rejects.status_code == 200
    errors = [item["error"] for item in rejects.json()["items"]]
    assert "Unknown sku UNKNOWN" in errors
    assert any("YYYY-MM-DD" in error or "greater than zero" in error for error in errors)
    assert "Unknown warehouse MISSING" in errors


def test_repeated_file_does_not_book_rows_twice(client):
    content = (FIXTURES / "bad-inventory.csv").read_bytes()
    headers = {"X-Tenant": "larkfield", "Idempotency-Key": "repeat-1"}
    first = client.post(
        "/api/v1/imports/inventory",
        headers=headers,
        files={"file": ("bad-inventory.csv", content, "text/csv")},
    )
    second = client.post(
        "/api/v1/imports/inventory",
        headers=headers,
        files={"file": ("bad-inventory.csv", content, "text/csv")},
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["repeated"] is True
    assert second.json()["id"] == first.json()["id"]
    valuation = client.get(
        "/api/v1/reports/valuation",
        headers={"X-Tenant": "larkfield"},
        params={"as_of": "2026-12-31"},
    )
    bolts = next(item for item in valuation.json()["items"] if item["sku"] == "BLT-0850")
    # seed receipt 80, seed issue 12, plus the one accepted row of 5
    assert bolts["quantity"] == "73.0000"


def test_other_tenant_cannot_read_an_import(client):
    content = (FIXTURES / "bad-inventory.csv").read_bytes()
    created = client.post(
        "/api/v1/imports/inventory",
        headers={"X-Tenant": "larkfield"},
        files={"file": ("bad-inventory.csv", content, "text/csv")},
    )
    stolen = client.get(
        f"/api/v1/imports/{created.json()['id']}",
        headers={"X-Tenant": "northfield"},
    )
    assert stolen.status_code == 404
