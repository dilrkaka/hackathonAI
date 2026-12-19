"""Smoke test the running local model and store without recording analytics."""
import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30, trust_env=False) as client:
        for query in (
            "сервер", "Windows Server", "сервак", "сервре", "cthdth", "антивирс",
            "Как восстановить файлы после сбоя?", "Хочу защитить компьютер от вирусов",
            "Нужно подключиться к рабочему компьютеру из дома",
            "Хочу сохранить файлы на случай поломки компьютера",
            "ноут для программиста", "зззззз", "каспер", "бэкап"
        ):
            result = client.post("/api/search/smart", json={
                "query": query, "limit": 20, "log": False
            }).raise_for_status().json()
            agent = result["agent"]
            rows = result["results"]
            assert agent["active"], query
            assert len({r["family"] for r in rows}) >= 4, query
            if "selected_id" in agent:
                assert rows[0]["id"] == agent["selected_id"], query
            print(query, "=>", agent["lookup"], len(result["products"]),
                  rows[0]["name"][:50], result["processing_time_ms"], flush=True)


if __name__ == "__main__":
    main()
