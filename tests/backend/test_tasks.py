"""
Tests for task API endpoints.
"""


def _create_task(client, **overrides):
    """Create a task and return the response."""
    payload = {"title": "Check dock 4", "priority": "high", "dueDate": "2025-12-01"}
    payload.update(overrides)
    return client.post("/api/tasks", json=payload)


class TestTasksEndpoints:
    """Test suite for the tasks endpoints."""

    def test_get_tasks_empty(self, client):
        """No tasks are returned before anything is created."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Creating a task returns 201 with a pending task."""
        response = _create_task(client)
        assert response.status_code == 201

        data = response.json()
        assert isinstance(data["id"], int)
        assert data["title"] == "Check dock 4"
        assert data["priority"] == "high"
        assert data["dueDate"] == "2025-12-01"
        assert data["status"] == "pending"

    def test_task_ids_do_not_collide_with_client_mock_tasks(self, client):
        """The client's mock tasks use ids 1-4, API tasks must stay above them."""
        assert _create_task(client).json()["id"] > 4

    def test_create_task_defaults_priority_and_trims_title(self, client):
        """Priority defaults to medium and the title is trimmed."""
        response = client.post("/api/tasks", json={"title": "  Count bins  ", "dueDate": "2025-12-01"})
        assert response.status_code == 201
        assert response.json()["priority"] == "medium"
        assert response.json()["title"] == "Count bins"

    def test_create_task_invalid_values(self, client):
        """Blank title, unknown priority, bad or missing date return 422."""
        invalid_payloads = [
            {"title": "", "priority": "high", "dueDate": "2025-12-01"},
            {"title": "   ", "priority": "high", "dueDate": "2025-12-01"},
            {"title": "x" * 201, "priority": "high", "dueDate": "2025-12-01"},
            {"title": "Ok", "priority": "urgent", "dueDate": "2025-12-01"},
            {"title": "Ok", "priority": "high", "dueDate": "tomorrow"},
            {"title": "Ok", "priority": "high"},
        ]
        for payload in invalid_payloads:
            assert client.post("/api/tasks", json=payload).status_code == 422, payload
        assert client.get("/api/tasks").json() == []

    def test_get_tasks_newest_first(self, client):
        """Tasks are listed newest first."""
        first = _create_task(client, title="First").json()
        second = _create_task(client, title="Second").json()

        data = client.get("/api/tasks").json()
        assert [t["id"] for t in data] == [second["id"], first["id"]]

    def test_toggle_task(self, client):
        """Toggling flips the status back and forth and returns the task."""
        task_id = _create_task(client).json()["id"]

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.status_code == 200
        assert response.json()["id"] == task_id
        assert response.json()["status"] == "completed"

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.json()["status"] == "pending"

    def test_toggle_nonexistent_task(self, client):
        """Toggling an unknown task returns 404."""
        response = client.patch("/api/tasks/999999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_task(self, client):
        """Deleting removes the task from the list."""
        task_id = _create_task(client).json()["id"]

        response = client.delete(f"/api/tasks/{task_id}")
        assert response.status_code == 204
        assert client.get("/api/tasks").json() == []

    def test_delete_nonexistent_task(self, client):
        """Deleting an unknown task returns 404."""
        response = client.delete("/api/tasks/999999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_task_ids_stay_unique_after_delete(self, client):
        """Deleting an older task never causes an id to be reused."""
        first = _create_task(client, title="First").json()
        second = _create_task(client, title="Second").json()
        client.delete(f"/api/tasks/{first['id']}")

        third = _create_task(client, title="Third").json()
        assert third["id"] not in (first["id"], second["id"])
