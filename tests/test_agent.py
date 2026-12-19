import unittest
from unittest.mock import patch

import httpx

from backend.app.search import agent
from src.search.engine import SearchEngine


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.engine = SearchEngine([
            dict(id=str(i), name=f"Кибер Бэкап {i}", available=True, price=500,
                 vendor="Киберпротект", category_path="Резервное копирование", params={})
            for i in range(6)
        ], log_path=None)
        active = patch.object(agent, "client", object())
        active.start()
        self.addCleanup(active.stop)

    def test_planning_and_selection(self):
        with patch.object(agent, "generate", side_effect=["бэкап", "2"]):
            out, info = agent.search(self.engine, "как восстановить фотографии", 4)
        self.assertTrue(info["active"])
        self.assertEqual(info["lookup"], "бэкап")
        self.assertEqual(info["selected_id"], out["results"][0]["id"])
        self.assertEqual(len({r["family"] for r in out["results"]}), 4)
        self.assertEqual(out["corrected"], "как восстановить фотографии")

    def test_timeout_keeps_catalog(self):
        with patch.object(agent, "generate", side_effect=httpx.ReadTimeout("timeout")):
            with self.assertLogs(agent.logger, "WARNING"):
                out, info = agent.search(self.engine, "бэкап", 4)
        self.assertFalse(info["active"])
        self.assertEqual(len(out["results"]), 4)

    def test_exact_name_preserved(self):
        with patch.object(agent, "generate", side_effect=["сервер", "1"]):
            out, info = agent.search(self.engine, "Кибер Бэкап 2", 4)
        self.assertEqual(info["lookup"], "Кибер Бэкап 2")
        self.assertEqual(out["results"][0]["role"], "match")

    def test_constraints(self):
        with patch.object(agent, "generate", return_value="антивирус"):
            self.assertEqual(agent.plan("защитить Windows на 2 года"), "антивирус windows на 24 мес.")
