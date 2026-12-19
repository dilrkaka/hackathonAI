"""Локальный запуск без подключения к облачной БД."""
import os
from pathlib import Path

import uvicorn


def main():
    data = Path(__file__).resolve().parent / "data"
    data.mkdir(exist_ok=True)
    feed = data / "Mindbox.yml.gz.xml"
    db = data / "softsearch.db"
    pending = data / "import.pending"
    os.environ["DATABASE_URL"] = "sqlite:///" + db.as_posix()

    from backend.scripts.import_catalog import import_catalog
    from backend.app.analytics.service import init_analytics
    from backend.app.search.loader import get_search_engine
    from backend.app.main import app
    from backend.app.search.runtime import local_model

    if not db.exists() or pending.exists():
        if not feed.is_file():
            raise SystemExit(f"Поместите распакованный XML в {feed}")
        pending.touch()
        import_catalog(str(feed))
        pending.unlink()

    init_analytics()
    get_search_engine()
    with local_model(data):
        print("Откройте http://127.0.0.1:8000/store/", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
