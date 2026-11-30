import re
from typing import Optional

import httpx
from bs4 import BeautifulSoup

from src.adapters.base import MediaProvider
from src.models.catalog import Episode, MediaItem, MediaType, PlaybackDescriptor, SearchResult, Season


class ImdbSuAdapter(MediaProvider):
    BASE_URL: str = "https://imdb.su"
    PLAYER_URL: str = "https://player.imdb.su"

    def __init__(self, base_url: str = "https://imdb.su", player_url: str = "https://player.imdb.su"):
        self._base = base_url.rstrip("/")
        self._player = player_url.rstrip("/")
        self._client = httpx.AsyncClient(
            base_url=self._base,
            follow_redirects=True,
            timeout=15.0,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "Accept-Language": "es-ES,es;q=0.9",
            },
        )

    @property
    def name(self) -> str:
        return "imdb_su"

    async def search(self, query: str) -> SearchResult:
        return SearchResult(items=[], total=0, query=query)

    async def get_catalog(self, category: Optional[str] = None) -> list[MediaItem]:
        return []

    async def get_seasons(self, media_id: str) -> list[Season]:
        return []

    async def get_episodes(self, media_id: str, season_number: int) -> list[Episode]:
        return []

    async def resolve_playback(self, media_id: str) -> PlaybackDescriptor:
        tt_id = media_id.removeprefix("imdb_su:")
        media_type = MediaType.MOVIE
        try:
            resp = await self._client.get(f"/api/type?id={tt_id}")
            if resp.status_code == 200 and resp.json().get("type") == "tv":
                media_type = MediaType.SERIES
        except Exception:
            media_type = MediaType.MOVIE

        if media_type == MediaType.SERIES:
            url = f"{self._player}/embed/tv/{tt_id}/1/1"
        else:
            url = f"{self._player}/embed/movie/{tt_id}"
        return PlaybackDescriptor(protocol="embed", url=url, headers={"Referer": f"{self._player}/"})

    async def get_details(self, media_id: str) -> MediaItem:
        tt_id = media_id.removeprefix("imdb_su:")
        media_type = MediaType.MOVIE
        try:
            type_resp = await self._client.get(f"/api/type?id={tt_id}")
            if type_resp.status_code == 200 and type_resp.json().get("type") == "tv":
                media_type = MediaType.SERIES
        except Exception:
            media_type = MediaType.MOVIE

        resp = await self._client.get(f"/title/{tt_id}/")
        if resp.status_code == 404:
            raise httpx.HTTPStatusError("Not found", request=resp.request, response=resp)
        if resp.status_code != 200:
            resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        title_tag = soup.find("h1") or soup.title
        title = title_tag.get_text(" ", strip=True) if title_tag else tt_id
        year_match = re.search(r"\b(19\d\d|20\d\d)\b", resp.text)
        year = int(year_match.group(1)) if year_match else None
        poster_tag = soup.find("meta", property="og:image")
        poster = poster_tag.get("content") if poster_tag and poster_tag.get("content") else None
        overview = None
        desc_tag = soup.find("meta", property="og:description")
        if desc_tag and desc_tag.get("content"):
            overview = desc_tag.get("content")
        else:
            article = soup.find("article")
            p_tag = article.find("p") if article else soup.find("p")
            overview = p_tag.get_text(" ", strip=True) if p_tag else None

        return MediaItem(
            media_id=f"imdb_su:{tt_id}",
            provider="imdb_su",
            provider_id=tt_id,
            external_id=tt_id,
            title=title,
            media_type=media_type,
            year=year,
            poster_url=poster,
            overview=overview,
            available_languages=["es"],
        )

    async def close(self) -> None:
        await self._client.aclose()
