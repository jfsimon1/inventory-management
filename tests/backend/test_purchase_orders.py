"""
Tests for purchase order API endpoints.
"""
from datetime import date, timedelta


def _first_backlog_item_id(client):
    """Return the id of a backlog item without a purchase order."""
    items = client.get("/api/backlog").json()
    assert len(items) > 0
    return items[0]["id"]


def _payload(backlog_item_id, **overrides):
    """Build a valid purchase order request body."""
    payload = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Supply",
        "quantity": 350,
        "unit_cost": 12.5,
        "expected_delivery_date": (date.today() + timedelta(days=14)).isoformat(),
        "notes": "Rush order",
    }
    payload.update(overrides)
    return payload


class TestPurchaseOrderEndpoints:
    """Test suite for the purchase order endpoints."""

    def test_create_purchase_order(self, client):
        """Creating a purchase order returns 201 with the full order."""
        backlog_item_id = _first_backlog_item_id(client)
        response = client.post("/api/purchase-orders", json=_payload(backlog_item_id))
        assert response.status_code == 201

        data = response.json()
        assert data["id"].startswith(f"PO-{date.today().year}-")
        assert data["backlog_item_id"] == backlog_item_id
        assert data["supplier_name"] == "Acme Supply"
        assert data["quantity"] == 350
        assert data["unit_cost"] == 12.5
        assert data["status"] == "Created"
        assert data["created_date"] == date.today().isoformat()
        assert data["notes"] == "Rush order"

    def test_create_purchase_order_without_notes(self, client):
        """Notes are optional."""
        payload = _payload(_first_backlog_item_id(client))
        del payload["notes"]
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 201
        assert response.json()["notes"] is None

    def test_create_purchase_order_trims_supplier_name(self, client):
        """Surrounding whitespace in the supplier name is removed."""
        payload = _payload(_first_backlog_item_id(client), supplier_name="  Acme Supply  ")
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 201
        assert response.json()["supplier_name"] == "Acme Supply"

    def test_create_purchase_order_ids_are_unique(self, client):
        """Two purchase orders for different items get different ids."""
        items = client.get("/api/backlog").json()
        first = client.post("/api/purchase-orders", json=_payload(items[0]["id"])).json()
        second = client.post("/api/purchase-orders", json=_payload(items[1]["id"])).json()
        assert first["id"] != second["id"]

    def test_create_purchase_order_unknown_backlog_item(self, client):
        """An unknown backlog item returns 404."""
        response = client.post("/api/purchase-orders", json=_payload("does-not-exist"))
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_purchase_order_duplicate_returns_409(self, client):
        """A backlog item can only have one purchase order."""
        backlog_item_id = _first_backlog_item_id(client)
        assert client.post("/api/purchase-orders", json=_payload(backlog_item_id)).status_code == 201

        response = client.post("/api/purchase-orders", json=_payload(backlog_item_id))
        assert response.status_code == 409
        assert "already has a purchase order" in response.json()["detail"]

    def test_create_purchase_order_past_delivery_date(self, client):
        """A delivery date in the past is rejected."""
        past = (date.today() - timedelta(days=1)).isoformat()
        payload = _payload(_first_backlog_item_id(client), expected_delivery_date=past)
        response = client.post("/api/purchase-orders", json=payload)
        assert response.status_code == 400
        assert "past" in response.json()["detail"].lower()

    def test_create_purchase_order_today_is_allowed(self, client):
        """A delivery date of today is accepted."""
        payload = _payload(_first_backlog_item_id(client), expected_delivery_date=date.today().isoformat())
        assert client.post("/api/purchase-orders", json=payload).status_code == 201

    def test_create_purchase_order_invalid_values(self, client):
        """Invalid quantity, cost, supplier or date return 422."""
        backlog_item_id = _first_backlog_item_id(client)
        invalid_overrides = [
            {"quantity": 0},
            {"quantity": -5},
            {"quantity": 1_000_001},
            {"unit_cost": 0},
            {"unit_cost": -1.5},
            {"supplier_name": ""},
            {"supplier_name": "   "},
            {"expected_delivery_date": "next week"},
            {"expected_delivery_date": "2030-02-30"},
        ]
        for overrides in invalid_overrides:
            response = client.post("/api/purchase-orders", json=_payload(backlog_item_id, **overrides))
            assert response.status_code == 422, overrides

        # Nothing was created by the rejected requests
        assert client.get(f"/api/purchase-orders/{backlog_item_id}").status_code == 404

    def test_create_purchase_order_missing_fields(self, client):
        """A body without required fields returns 422."""
        response = client.post("/api/purchase-orders", json={"backlog_item_id": "1"})
        assert response.status_code == 422

    def test_get_purchase_order_by_backlog_item(self, client):
        """A created purchase order can be fetched by its backlog item id."""
        backlog_item_id = _first_backlog_item_id(client)
        created = client.post("/api/purchase-orders", json=_payload(backlog_item_id)).json()

        response = client.get(f"/api/purchase-orders/{backlog_item_id}")
        assert response.status_code == 200
        assert response.json() == created

    def test_get_nonexistent_purchase_order(self, client):
        """A backlog item without a purchase order returns 404."""
        response = client.get("/api/purchase-orders/does-not-exist")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_backlog_flags_item_with_purchase_order(self, client):
        """The backlog endpoint reports has_purchase_order after creation."""
        backlog_item_id = _first_backlog_item_id(client)
        before = {i["id"]: i for i in client.get("/api/backlog").json()}
        assert before[backlog_item_id]["has_purchase_order"] is False

        client.post("/api/purchase-orders", json=_payload(backlog_item_id))

        after = {i["id"]: i for i in client.get("/api/backlog").json()}
        assert after[backlog_item_id]["has_purchase_order"] is True
        others = [i for i_id, i in after.items() if i_id != backlog_item_id]
        assert all(i["has_purchase_order"] is False for i in others)
