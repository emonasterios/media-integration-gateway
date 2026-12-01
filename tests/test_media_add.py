from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.media_add import router as media_add_router
from src.api.routes import _get_catalog
from src.models.catalog import MediaItem, MediaType


class DummyAdapter:
    def __init__(self, result=None, exc: Exception | None = None):
        self.result = result
        self.exc = exc

    async def get_details(self, _media_id: str):
        if self.exc is not None:
            raise self.exc
        return self.result


class DummyCatalog:
    def __init__(self, provider=None, cache=None):
        self._provider = provider
        self.cache = cache

    def get_provider(self, provider: str):
        return self._provider if provider == "imdb_su" else None

    async def _save_to_cache(self, provider: str, item: MediaItem):
        if self.cache is not None:
            await self.cache.save_media(
                {
                    "title": item.title,
                    "original_title": item.title,
                    "media_type": item.media_type.value,
                    "year": item.year,
                    "synopsis": item.overview,
                    "poster_url": item.poster_url,
                },
                [{"provider": provider, "url": item.provider_id, "quality": "auto", "language": "es"}],
            )


@pytest.fixture
def app_with_media_route():
    app = FastAPI()
    app.dependency_overrides[_get_catalog] = lambda: DummyCatalog()
    app.include_router(media_add_router)
    return app


def test_add_media_invalid_provider(app_with_media_route):
    client = TestClient(app_with_media_route)
    response = client.post("/api/v1/media", json={"tt_id": "tt0133093", "provider": "otro"})
    assert response.status_code == 400


def test_add_media_invalid_tt_id(app_with_media_route):
    client = TestClient(app_with_media_route)
    response = client.post("/api/v1/media", json={"tt_id": "12345", "provider": "imdb_su"})
    assert response.status_code == 400


def test_add_media_not_found(app_with_media_route):
    app_with_media_route.dependency_overrides[_get_catalog] = lambda: DummyCatalog(
        provider=DummyAdapter(exc=httpx.HTTPStatusError("Not found", request=None, response=type("R", (), {"status_code": 404})()))
    )
    client = TestClient(app_with_media_route)
    response = client.post("/api/v1/media", json={"tt_id": "tt0133093", "provider": "imdb_su"})
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_add_media_success(app_with_media_route):
    item = MediaItem(
        media_id="imdb_su:tt0133093",
        title="The Matrix",
        media_type=MediaType.MOVIE,
        year=1999,
        poster_url="https://example.com/poster.jpg",
        overview="A computer hacker learns about the true nature of reality.",
        provider="imdb_su",
        provider_id="tt0133093",
        genres=["Action", "Sci-Fi"],
    )
    save_media = AsyncMock(return_value=None)
    cache = type("Cache", (), {"save_media": save_media})()
    app_with_media_route.dependency_overrides[_get_catalog] = lambda: DummyCatalog(
        provider=DummyAdapter(result=item),
        cache=cache,
    )
    client = TestClient(app_with_media_route)
    response = client.post("/api/v1/media", json={"tt_id": "tt0133093", "provider": "imdb_su"})
    assert response.status_code == 201
    assert response.json() == item.model_dump(mode="json")
    save_media.assert_awaited_once()
