"""Endpoint para alta de media por TT ID."""

from __future__ import annotations

import json
import re

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from src.api.routes import _get_catalog
from src.models.catalog import MediaItem
from src.services.catalog import CatalogService

router = APIRouter(prefix="/api/v1", tags=["media"])


@router.post("/media", status_code=status.HTTP_201_CREATED, response_model=MediaItem)
async def add_media(
    body: dict,
    catalog: CatalogService = Depends(_get_catalog),
):
    provider = body.get("provider")
    if provider != "imdb_su":
        raise HTTPException(status_code=400, detail="Provider no soportado. Use: imdb_su")

    tt_id = body.get("tt_id")
    if not isinstance(tt_id, str) or not re.match(r"^tt\d+$", tt_id):
        raise HTTPException(
            status_code=400,
            detail="TT ID inválido: debe ser formato tt seguido de dígitos",
        )

    adapter = catalog.get_provider(provider)
    if adapter is None:
        raise HTTPException(status_code=400, detail=f"Provider no registrado: {provider}")

    try:
        item = await adapter.get_details(f"{provider}:{tt_id}")
    except httpx.HTTPStatusError as exc:
        response = getattr(exc, "response", None)
        if response is not None and response.status_code == 404:
            raise HTTPException(status_code=404, detail=f"Contenido no encontrado: {tt_id}")
        raise HTTPException(status_code=500, detail=str(exc))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    if item is None:
        raise HTTPException(status_code=404, detail=f"Contenido no encontrado: {tt_id}")

    if catalog.cache is not None:
        item_data = {
            "title": item.title,
            "original_title": item.title,
            "media_type": item.media_type.value,
            "year": item.year,
            "synopsis": item.overview,
            "poster_url": item.poster_url,
            "genres": json.dumps(item.genres or []),
        }
        sources_data = [
            {
                "provider": provider,
                "url": tt_id,
                "quality": "auto",
                "language": "es",
            }
        ]
        await catalog.cache.save_media(item_data, sources_data)

    return item
