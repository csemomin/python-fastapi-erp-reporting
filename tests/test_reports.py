def test_monthly_movements_are_paginated(client):
    response = client.get(
        "/api/v1/reports/stock-movements",
        headers={"X-Tenant": "larkfield"},
        params={"year": 2026, "month": 12, "page": 1, "page_size": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 3
    assert len(body["items"]) == 2
    assert body["items"][0]["sku"] <= body["items"][1]["sku"]


def test_reconciliation_shows_sales_that_were_not_issued(client):
    response = client.get(
        "/api/v1/reports/reconciliation",
        headers={"X-Tenant": "larkfield"},
        params={"year": 2026, "month": 12},
    )
    assert response.status_code == 200
    washers = next(item for item in response.json()["items"] if item["sku"] == "WSH-0088")
    assert washers["sales_quantity"] == "8.0000"
    assert washers["issued_quantity"] == "10.0000"
    assert washers["difference"] == "-2.0000"


def test_northfield_starts_empty_and_cannot_see_larkfield_stock(client):
    response = client.get(
        "/api/v1/reports/valuation",
        headers={"X-Tenant": "northfield"},
        params={"as_of": "2026-12-31"},
    )
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total_value"] == "0"
