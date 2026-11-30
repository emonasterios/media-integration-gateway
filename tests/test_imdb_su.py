import pytest
import httpx

from pytest_httpx import HTTPXMock
from src.adapters.imdb_su import ImdbSuAdapter
from src.models.catalog import MediaType, SearchResult


@pytest.fixture
def adapter():
    return ImdbSuAdapter()


@pytest.mark.asyncio
async def test_name_returns_imdb_su(adapter):
    assert adapter.name == "imdb_su"


@pytest.mark.asyncio
async def test_search_returns_empty(adapter):
    result = await adapter.search("matrix")
    assert result == SearchResult(items=[], total=0, query="matrix")


@pytest.mark.asyncio
async def test_get_catalog_returns_empty(adapter):
    assert await adapter.get_catalog() == []


@pytest.mark.asyncio
async def test_get_seasons_returns_empty(adapter):
    assert await adapter.get_seasons("tt0133093") == []


@pytest.mark.asyncio
async def test_get_episodes_returns_empty(adapter):
    assert await adapter.get_episodes("tt0133093", 1) == []


@pytest.mark.asyncio
async def test_get_details_movie(httpx_mock: HTTPXMock, adapter):
    httpx_mock.add_response(url="https://imdb.su/api/type?id=tt0133093", json={"type": "movie"})
    httpx_mock.add_response(
        url="https://imdb.su/title/tt0133093/",
        text="""
        <html><head>
        <meta property='og:image' content='https://img.example/poster.jpg'/>
        <meta property='og:description' content='Una simulación.'/>
        </head><body><h1>The Matrix</h1>1999</body></html>
        """,
    )
    item = await adapter.get_details("tt0133093")
    assert item.media_id == "imdb_su:tt0133093"
    assert item.provider == "imdb_su"
    assert item.provider_id == "tt0133093"
    assert item.external_id == "tt0133093"
    assert item.title == "The Matrix"
    assert item.media_type == MediaType.MOVIE
    assert item.year == 1999
    assert item.poster_url == "https://img.example/poster.jpg"
    assert item.overview == "Una simulación."
    assert item.available_languages == ["es"]


@pytest.mark.asyncio
async def test_get_details_series(httpx_mock: HTTPXMock, adapter):
    httpx_mock.add_response(url="https://imdb.su/api/type?id=tt6468322", json={"type": "tv"})
    httpx_mock.add_response(url="https://imdb.su/title/tt6468322/", text="<html><body><h1>La Casa de Papel</h1>2017</body></html>")
    item = await adapter.get_details("tt6468322")
    assert item.media_type == MediaType.SERIES


@pytest.mark.asyncio
async def test_get_details_strips_prefix(httpx_mock: HTTPXMock, adapter):
    httpx_mock.add_response(url="https://imdb.su/api/type?id=tt0133093", json={"type": "movie"})
    httpx_mock.add_response(url="https://imdb.su/title/tt0133093/", text="<html><body><h1>The Matrix</h1></body></html>")
    await adapter.get_details("imdb_su:tt0133093")
    assert httpx_mock.get_requests()[1].url == httpx.URL("https://imdb.su/title/tt0133093/")


@pytest.mark.asyncio
async def test_resolve_playback_movie(httpx_mock: HTTPXMock, adapter):
    httpx_mock.add_response(url="https://imdb.su/api/type?id=tt0133093", json={"type": "movie"})
    result = await adapter.resolve_playback("tt0133093")
    assert result.protocol == "embed"
    assert result.url == "https://player.imdb.su/embed/movie/tt0133093"


@pytest.mark.asyncio
async def test_resolve_playback_tv(httpx_mock: HTTPXMock, adapter):
    httpx_mock.add_response(url="https://imdb.su/api/type?id=tt6468322", json={"type": "tv"})
    result = await adapter.resolve_playback("tt6468322")
    assert result.url == "https://player.imdb.su/embed/tv/tt6468322/1/1"


@pytest.mark.asyncio
async def test_close(adapter):
    await adapter.close()
