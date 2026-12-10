"""
Tests for restocking API endpoints.
"""
from datetime import datetime, timedelta

import pytest


def _get_forecasts(client):
    """Fetch demand forecasts keyed by SKU."""
    response = client.get("/api/demand")
    assert response.status_code == 200
    return {f["item_sku"]: f for f in response.json()}


class TestDemandForecastRestockingFields:
    """Test suite for the restocking fields added to demand forecasts."""

    def test_demand_forecasts_have_restocking_fields(self, client):
        """Every forecast exposes unit cost, supplier and lead time."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) == 9

        for forecast in data:
            assert "unit_cost" in forecast
            assert "supplier_name" in forecast
            assert "lead_time_days" in forecast

    def test_demand_restocking_field_types(self, client):
        """Restocking fields have valid types and ranges."""
        for forecast in client.get("/api/demand").json():
            assert isinstance(forecast["unit_cost"], (int, float))
            assert forecast["unit_cost"] > 0
            assert isinstance(forecast["supplier_name"], str)
            assert forecast["supplier_name"]
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["lead_time_days"] > 0


class TestRestockingOrdersEndpoints:
    """Test suite for the restocking orders endpoints."""

    def test_get_restocking_orders_empty(self, client):
        """No orders are returned before anything is submitted."""
        response = client.get("/api/restocking-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restocking_order(self, client):
        """Submitting a valid order returns 201 with the full order."""
        payload = {
            "budget": 10000,
            "items": [
                {"sku": "WDG-001", "quantity": 100},
                {"sku": "FLT-405", "quantity": 200},
            ],
        }
        response = client.post("/api/restocking-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        for field in ["id", "order_number", "items", "total_value", "budget",
                      "lead_time_days", "submitted_at", "expected_delivery", "status"]:
            assert field in order
        assert order["status"] == "Submitted"
        assert order["budget"] == 10000
        assert order["order_number"].startswith("RST-")
        assert len(order["items"]) == 2

    def test_restocking_order_item_structure(self, client):
        """Order items carry server-side name, price, supplier and lead time."""
        forecasts = _get_forecasts(client)
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 5000, "items": [{"sku": "WDG-001", "quantity": 10}]},
        )
        assert response.status_code == 201

        item = response.json()["items"][0]
        assert item["sku"] == "WDG-001"
        assert item["item_name"] == forecasts["WDG-001"]["item_name"]
        assert item["quantity"] == 10
        assert item["unit_cost"] == forecasts["WDG-001"]["unit_cost"]
        assert item["supplier_name"] == forecasts["WDG-001"]["supplier_name"]
        assert item["lead_time_days"] == forecasts["WDG-001"]["lead_time_days"]

    def test_restocking_order_total_value_calculation(self, client):
        """Total value equals the sum of quantity * unit cost per line."""
        forecasts = _get_forecasts(client)
        items = [
            {"sku": "WDG-001", "quantity": 100},
            {"sku": "PSU-501", "quantity": 37},
            {"sku": "CTL-330", "quantity": 5},
        ]
        response = client.post(
            "/api/restocking-orders", json={"budget": 50000, "items": items}
        )
        assert response.status_code == 201

        order = response.json()
        expected = sum(i["quantity"] * forecasts[i["sku"]]["unit_cost"] for i in items)
        assert abs(order["total_value"] - expected) < 0.01
        for line in order["items"]:
            assert abs(line["line_total"] - line["quantity"] * line["unit_cost"]) < 0.01

    def test_restocking_order_lead_time_is_longest_item(self, client):
        """Order lead time is the longest lead time among its items."""
        forecasts = _get_forecasts(client)
        skus = ["FLT-405", "BRG-102", "WDG-001"]
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 50000, "items": [{"sku": s, "quantity": 1} for s in skus]},
        )
        assert response.status_code == 201

        order = response.json()
        assert order["lead_time_days"] == max(forecasts[s]["lead_time_days"] for s in skus)

    def test_restocking_order_dates_format(self, client):
        """Dates are ISO 8601 and expected delivery follows the lead time."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 5000, "items": [{"sku": "WDG-001", "quantity": 10}]},
        )
        order = response.json()

        submitted = datetime.fromisoformat(order["submitted_at"])
        expected = datetime.fromisoformat(order["expected_delivery"])
        assert "T" in order["submitted_at"]
        assert expected - submitted == timedelta(days=order["lead_time_days"])

    def test_restocking_order_at_exact_budget(self, client):
        """An order whose total equals the budget is accepted."""
        # 10 * 12.5 = 125.0
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 125, "items": [{"sku": "WDG-001", "quantity": 10}]},
        )
        assert response.status_code == 201

    def test_get_restocking_orders_after_create(self, client):
        """A submitted order is returned by the list endpoint."""
        created = client.post(
            "/api/restocking-orders",
            json={"budget": 5000, "items": [{"sku": "WDG-001", "quantity": 10}]},
        ).json()

        response = client.get("/api/restocking-orders")
        assert response.status_code == 200

        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == created["id"]
        assert data[0]["order_number"] == created["order_number"]

    def test_restocking_orders_newest_first(self, client):
        """Orders are listed newest first with increasing order numbers."""
        numbers = []
        for _ in range(3):
            response = client.post(
                "/api/restocking-orders",
                json={"budget": 5000, "items": [{"sku": "WDG-001", "quantity": 10}]},
            )
            numbers.append(response.json()["order_number"])

        listed = [o["order_number"] for o in client.get("/api/restocking-orders").json()]
        assert len(set(numbers)) == 3
        assert listed == list(reversed(numbers))

    def test_create_restocking_order_unknown_sku(self, client):
        """An unknown SKU is rejected with a 400."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 5000, "items": [{"sku": "NOPE-999", "quantity": 1}]},
        )
        assert response.status_code == 400
        assert "unknown sku" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_over_budget(self, client):
        """An order whose total exceeds the budget is rejected with a 400."""
        # 10 * 12.5 = 125.0, just above the 124.99 budget
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 124.99, "items": [{"sku": "WDG-001", "quantity": 10}]},
        )
        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_ignores_client_prices(self, client):
        """Prices sent by the client are ignored; the server price is used."""
        forecasts = _get_forecasts(client)
        response = client.post(
            "/api/restocking-orders",
            json={
                "budget": 5000,
                "items": [{"sku": "WDG-001", "quantity": 10, "unit_cost": 0.01}],
            },
        )
        assert response.status_code == 201
        assert response.json()["items"][0]["unit_cost"] == forecasts["WDG-001"]["unit_cost"]

    def test_create_restocking_order_duplicate_sku(self, client):
        """The same SKU twice in one order is rejected with a 400."""
        response = client.post(
            "/api/restocking-orders",
            json={
                "budget": 5000,
                "items": [
                    {"sku": "WDG-001", "quantity": 1},
                    {"sku": "WDG-001", "quantity": 2},
                ],
            },
        )
        assert response.status_code == 400
        assert "duplicate" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_infinite_budget(self, client):
        """An infinite budget is rejected instead of bypassing the budget check."""
        response = client.post(
            "/api/restocking-orders",
            content='{"budget": Infinity, "items": [{"sku": "WDG-001", "quantity": 1}]}',
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 400
        assert "finite" in response.json()["detail"].lower()
        assert client.get("/api/restocking-orders").json() == []

    def test_create_restocking_order_quantity_too_large(self, client):
        """Quantities above the upper bound fail validation."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 1e12, "items": [{"sku": "WDG-001", "quantity": 1_000_001}]},
        )
        assert response.status_code == 422

    def test_create_restocking_order_empty_items(self, client):
        """An order without items fails validation."""
        response = client.post(
            "/api/restocking-orders", json={"budget": 5000, "items": []}
        )
        assert response.status_code == 422

    @pytest.mark.parametrize("quantity", [0, -5])
    def test_create_restocking_order_invalid_quantity(self, client, quantity):
        """Zero or negative quantities fail validation."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": 5000, "items": [{"sku": "WDG-001", "quantity": quantity}]},
        )
        assert response.status_code == 422

    @pytest.mark.parametrize("budget", [0, -100])
    def test_create_restocking_order_invalid_budget(self, client, budget):
        """A zero or negative budget fails validation."""
        response = client.post(
            "/api/restocking-orders",
            json={"budget": budget, "items": [{"sku": "WDG-001", "quantity": 1}]},
        )
        assert response.status_code == 422

    def test_create_restocking_order_missing_body_fields(self, client):
        """A body without budget or items fails validation."""
        response = client.post("/api/restocking-orders", json={})
        assert response.status_code == 422
