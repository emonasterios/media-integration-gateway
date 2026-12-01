# Fix: media_add.py AttributeError catalog.cache

## PROBLEMA
`POST /api/v1/media` falla con `AttributeError: 'CatalogService' object has no attribute 'cache'`

El archivo `src/api/media_add.py` (generado por fábrica) usa `catalog.cache` pero el atributo real es `catalog._cache`. La forma correcta de guardar es llamar a `catalog._save_to_cache(provider, item)` que ya construye `item_data` y `sources_data` internamente.

## QUÉ CAMBIAR

### src/api/media_add.py (línea 53-71)

Reemplazar el bloque:
```python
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
```

Por:
```python
    await catalog._save_to_cache(provider, item)
```

También eliminar el `import json` de la línea 5 si ya no se usa.

## QUÉ NO TOCAR
- Nada más en `media_add.py`
- Nada en `src/services/catalog.py`
- Nada en `src/adapters/imdb_su.py`

## ACEPTACION

```
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python -c "import ast; ast.parse(open('src/api/media_add.py').read()); print('syntax ok')"
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python -m pytest tests/ -v -x
```

## PREMISES
- src/api/media_add.py:53 usa `catalog.cache` que no existe
- src/services/catalog.py:142 `_save_to_cache` es el método correcto
- src/services/catalog.py:67 el atributo cache es `self._cache` (privado)
- src/adapters/imdb_su.py:94-95 MediaItem tiene `provider="imdb_su"` y `provider_id=tt_id`
