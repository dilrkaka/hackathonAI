"""Read-only demo gateway. Never forward arbitrary paths, headers or cookies."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.middleware.gzip import GZipMiddleware

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
ASSETS = {
    "index.html", "product.html", "compare.html", "css/style.css",
    "js/config.js", "js/common.js", "js/mock.js", "js/api.js",
    "js/home.js", "js/product.js", "js/compare.js",
}
LOCAL_STORE = "http://127.0.0.1:8000"


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(base_url=LOCAL_STORE, trust_env=False, timeout=17) as store:
        app.state.store = store
        app.state.capacity = asyncio.Semaphore(4)
        yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1500)


@app.middleware("http")
async def bounds(request: Request, call_next):
    if request.method == "POST":
        size = request.headers.get("content-length", "")
        if not size.isdigit() or len(size) > 4 or int(size) > 4096:
            return Response(status_code=413)
    response = await call_next(request)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "img-src 'self' data: https:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com"
    )
    return response


@app.get("/")
async def home():
    return RedirectResponse("/store/")


@app.get("/store/{asset:path}")
async def frontend(asset: str):
    asset = asset or "index.html"
    if asset not in ASSETS:
        raise HTTPException(404)
    if asset == "js/config.js":
        config = (FRONTEND / asset).read_text(encoding="utf-8")
        return Response(config + "\nwindow.APP_CONFIG.PUBLIC_DEMO = true;", media_type="text/javascript")
    return FileResponse(FRONTEND / asset)


async def catalog(path, **kwargs):
    if app.state.capacity.locked():
        raise HTTPException(429, "Поиск занят, повторите через несколько секунд")
    async with app.state.capacity:
        try:
            result = await app.state.store.request("POST" if "json" in kwargs else "GET", path, **kwargs)
            if result.status_code != 200:
                raise HTTPException(404 if result.status_code == 404 else 502)
            data = result.json()
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Поиск временно недоступен") from None
    data.pop("popular_recommendations", None)
    for key in ("results", "products", "recommendations", "alternatives"):
        for item in data.get(key, []):
            item.pop("popularity", None)
            item.pop("is_popular", None)
    return data


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=4, ge=4, le=20)


@app.post("/api/search/{mode}")
async def search(mode: Literal["smart", "baseline"], body: Search):
    if not body.query.strip():
        raise HTTPException(400)
    return await catalog(f"/api/search/{mode}", json={**body.model_dump(), "log": False})


@app.get("/api/suggestions")
async def suggestions(q: str = Query(min_length=2, max_length=100)):
    return await catalog("/api/suggestions", params={"q": q})


@app.get("/api/{kind}/{product_id}")
async def item(kind: Literal["products", "recommendations"], product_id: int):
    return await catalog(f"/api/{kind}/{product_id}")
