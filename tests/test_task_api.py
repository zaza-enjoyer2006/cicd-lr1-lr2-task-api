import unittest

from fastapi.testclient import TestClient

from database import database_engine
from migrate import upgrade
from task_api import TaskInput, TaskStore, create_app


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.engine = database_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        upgrade(self.engine)


class TaskStoreTests(DatabaseTestCase):
    def test_ids_are_not_reused(self):
        store = TaskStore(self.engine)
        first = store.create(TaskInput(title="First"))
        store.delete(first.id)
        second = store.create(TaskInput(title="Second"))
        self.assertGreater(second.id, first.id)
        self.assertEqual(store.list(), [second])

    def test_replacing_missing_task_does_not_create_one(self):
        store = TaskStore(self.engine)
        with self.assertRaises(KeyError):
            store.replace(99, TaskInput(title="Missing"))
        self.assertEqual(store.list(), [])


class TaskApiTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(create_app(self.engine)))

    def test_crud(self):
        self.assertEqual(self.client.get("/api/tasks").json(), [])
        result = self.client.post("/api/tasks", json={"title": "Review CI"})
        self.assertEqual(result.status_code, 201)
        location = result.headers["Location"]
        self.assertEqual(location, "/api/tasks/1")
        self.assertEqual(result.json(), {"id": 1, "title": "Review CI", "done": False})
        self.assertEqual(self.client.get(location).json(), result.json())
        self.assertEqual(self.client.get("/api/tasks").json(), [result.json()])
        updated = self.client.put(location, json={"title": "Review CI", "done": True})
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.json()["done"])
        self.assertEqual(self.client.get(location).json(), updated.json())
        deleted = self.client.delete(location)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(deleted.content, b"")
        self.assertEqual(self.client.get(location).status_code, 404)
        self.assertEqual(self.client.get("/api/tasks").json(), [])

    def test_missing_task_errors(self):
        for method, kwargs in [("GET", {}), ("PUT", {"json": {"title": "Missing"}}), ("DELETE", {})]:
            with self.subTest(method=method):
                response = self.client.request(method, "/api/tasks/99", **kwargs)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {"detail": "Task not found"})

    def test_invalid_inputs(self):
        for data in [{}, {"title": "   "}, {"title": "x" * 121}, {"title": 1},
                     {"title": "Task", "done": "true"}, {"title": "Task", "id": 5}]:
            with self.subTest(data=data):
                self.assertEqual(self.client.post("/api/tasks", json=data).status_code, 422)
        self.assertEqual(self.client.get("/api/tasks/no-id").status_code, 422)
        self.assertEqual(self.client.get("/api/tasks").json(), [])

    def test_openapi_and_swagger(self):
        schema = self.client.get("/openapi.json").json()
        collection = schema["paths"]["/api/tasks"]
        item = schema["paths"]["/api/tasks/{task_id}"]
        self.assertEqual(set(collection), {"get", "post"})
        self.assertEqual(set(item), {"get", "put", "delete"})
        self.assertIn("Location", collection["post"]["responses"]["201"]["headers"])
        self.assertIn("404", item["get"]["responses"])
        self.assertNotIn("content", item["delete"]["responses"]["204"])
        self.assertIn("Swagger UI", self.client.get("/docs").text)
