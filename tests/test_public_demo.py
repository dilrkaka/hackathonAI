import unittest

import httpx
from fastapi.testclient import TestClient

from backend.app.public_demo import app
from share import ADDRESS


class DemoTests(unittest.TestCase):
    def test_only_guest_link_is_captured(self):
        self.assertIsNone(ADDRESS.search("https://admin.localhost.run/"))
        self.assertIsNone(ADDRESS.search("https://localhost.run/docs/"))
        visitor = "https://a1b2c3.app.lhr.life"
        self.assertEqual(ADDRESS.search("tls termination, " + visitor).group(), visitor)

    def test_denies_internal_routes(self):
        with TestClient(app) as visitor:
            for path in ("/docs", "/openapi.json", "/api/analytics", "/store/analytics.html",
                         "/api/products", "/completion", "/.env", "/data/softsearch.db"):
                self.assertEqual(visitor.get(path).status_code, 404, path)
            self.assertEqual(visitor.post("/api/events", json={}).status_code, 404)
            self.assertEqual(visitor.get("/").status_code, 200)
            self.assertIn("PUBLIC_DEMO = true", visitor.get("/store/js/config.js").text)

    def test_ignores_tracking_and_hides_internal_fields(self):
        class Store:
            async def request(self, method, path, **kwargs):
                self.sent = method, path, kwargs
                return httpx.Response(200, json={
                    "products": [{"id": "42", "popularity": 7, "is_popular": True}],
                    "popular_recommendations": [{"id": "55"}],
                })

        with TestClient(app) as visitor:
            store = app.state.store = Store()
            result = visitor.post("/api/search/smart", json={
                "query": "сервер", "log": True, "request_id": "untrusted",
            }, headers={"Cookie": "test=1"})
            self.assertEqual(store.sent, ("POST", "/api/search/smart",
                                         {"json": {"query": "сервер", "limit": 4, "log": False}}))
            self.assertEqual(result.json(), {"products": [{"id": "42"}]})

    def test_bounds(self):
        with TestClient(app) as visitor:
            path = "/api/search/smart"
            self.assertEqual(visitor.post(path, json={"query": "a" * 201}).status_code, 422)
            self.assertEqual(visitor.post(path, content=b"x" * 5000).status_code, 413)
            self.assertEqual(visitor.post(path, json={"query": "a", "limit": 200}).status_code, 422)
