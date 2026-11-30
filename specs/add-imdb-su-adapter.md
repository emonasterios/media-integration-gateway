# Agregar adapter imdb_su + endpoint para agregar películas individuales por TT ID

## Contexto

El Gateway actual tiene dos adapters (cuevana3, cuevan_net) que descubren catálogos navegando páginas de listado. imdb.su NO tiene páginas de listado — solo páginas individuales `/title/tt{ID}/`. Se necesita un adapter que resuelva TT IDs individuales y un endpoint API para agregar películas una por una al catálogo.

## Qué hacer

### 1. Crear `src/adapters/imdb_su.py`

Adapter que implementa `MediaProvider` para la red PlayIMDb (`imdb.su` → `player.imdb.su`).

**URLs base:**
- Sitio: `https://imdb.su`
- Player: `https://player.imdb.su`
- API tipo: `https://imdb.su/api/type?id={tt_id}` (devuelve `{"type":"movie"}` o `{"type":"tv"}`)

**Métodos a implementar:**

```python
class ImdbSuAdapter(MediaProvider):
    BASE_URL = "https://imdb.su"
    PLAYER_URL = "https://player.imdb.su"

    @property
    def name(self) -> str:
        return "imdb_su"

    async def search(self, query: str) -> SearchResult:
        # imdb.su no tiene endpoint de búsqueda. Devolver vacío.
        return SearchResult(items=[], total=0, query=query)

    async def get_details(self, media_id: str) -> MediaItem:
        # media_id formato: "imdb_su:tt0133093" (con prefijo) o "tt0133093" (sin prefijo)
        # 1. Extraer TT ID (quitar prefijo "imdb_su:" si existe)
        # 2. Llamar a GET https://imdb.su/api/type?id={tt_id} para detectar tipo
        #    - Si response status != 200 o body vacío, asumir "movie"
        # 3. Hacer GET a https://imdb.su/title/{tt_id}/ con headers de navegador
        # 4. Parsear HTML con BeautifulSoup:
        #    - Título: <title> tag o <h1>
        #    - Año: regex \b(19|20)\d{2}\b en el texto de la página
        #    - Poster: meta og:image
        #    - Sinopsis: meta og:description o primer <p> del article
        # 5. Retornar MediaItem con:
        #    - media_id = f"imdb_su:{tt_id}"
        #    - provider = "imdb_su"
        #    - provider_id = tt_id
        #    - external_id = tt_id  (el TT ID como identificador externo)
        #    - media_type = MediaType.MOVIE o MediaType.SERIES según api/type
        #    - available_languages = ["es"]

    async def get_seasons(self, media_id: str) -> list[Season]:
        # imdb.su no expone temporadas de forma estructurada.
        # Devolver lista vacía.

    async def get_episodes(self, media_id: str, season_number: int) -> list[Episode]:
        # imdb.su no expone episodios de forma estructurada.
        # Devolver lista vacía.

    async def resolve_playback(self, media_id: str) -> PlaybackDescriptor:
        # 1. Extraer TT ID del media_id
        # 2. Detectar tipo vía api/type
        # 3. Construir URL del player:
        #    - movie: https://player.imdb.su/embed/movie/{tt_id}
        #    - tv:    https://player.imdb.su/embed/tv/{tt_id}/1/1 (S1E1 por defecto)
        # 4. Retornar PlaybackDescriptor(protocol="embed", url=player_url, headers={
        #       "Referer": "https://player.imdb.su/"
        #    })

    async def get_catalog(self, category: Optional[str] = None) -> list[MediaItem]:
        # imdb.su no tiene catálogo navegable. Devolver lista vacía.
        # El poblado se hace vía el endpoint POST /api/v1/media (ver punto 2).
        return []
```

**httpx client:** usar configuración similar a Cuevana3Adapter:
```python
self._client = httpx.AsyncClient(
    base_url=self._base,
    follow_redirects=True,
    timeout=15.0,
    headers={
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "es-ES,es;q=0.9",
    },
)
```

**Método close:** `await self._client.aclose()`

### 2. Crear `src/api/media_add.py` — endpoint POST para agregar películas individuales

```python
router = APIRouter(prefix="/api/v1", tags=["media"])

@router.post("/media", status_code=201)
async def add_media(
    body: dict,
    catalog: CatalogService = Depends(_get_catalog),
):
    """Agregar una película o serie individual al catálogo por TT ID.
    
    Body esperado:
    {
        "tt_id": "tt0133093",
        "provider": "imdb_su"
    }
    
    Responde 201 con el MediaItem creado, o 400 si el tt_id es inválido,
    o 404 si el contenido no existe en el provider.
    """
```

**Lógica del endpoint:**
1. Validar que `tt_id` empieza con "tt" seguido de dígitos (regex `^tt\d+$`)
2. Validar que `provider` es "imdb_su" (único soportado por ahora)
3. Obtener el adapter vía `catalog.get_provider("imdb_su")`
4. Llamar `adapter.get_details(f"imdb_su:{tt_id}")`
5. Guardar en BD vía `CatalogCache.save_media()`:
   - `item_data`: title, original_title, media_type.value, year, synopsis=overview, poster_url, genres="[]"
   - `sources_data`: [{provider: "imdb_su", url: tt_id, quality: "auto", language: "es"}]
6. Retornar el MediaItem con status 201

**Errores:**
- tt_id inválido → HTTP 400 `{"detail": "TT ID inválido: debe ser formato tt seguido de dígitos"}`
- provider no soportado → HTTP 400 `{"detail": "Provider no soportado. Use: imdb_su"}`
- Contenido no encontrado → HTTP 404 `{"detail": "Contenido no encontrado: {tt_id}"}`
- Error interno → HTTP 500

### 3. Modificar `src/main.py`

**Imports nuevos:**
```python
from src.adapters.imdb_su import ImdbSuAdapter
from src.api.media_add import router as media_add_router
```

**En lifespan (dentro del bloque `else:` de producción):**
- Crear `imdb_su = ImdbSuAdapter()`
- Agregarlo a la lista de providers: `CatalogService(providers=[adapter, cuevan_net, imdb_su], cache=CatalogCache(db))`
- Agregar `await imdb_su.close()` en el shutdown (después de cuevan_net.close())

**Registrar router:**
```python
app.include_router(media_add_router)
```

### 4. Crear `tests/test_imdb_su.py`

Tests unitarios con httpx mock para los métodos del adapter:

- `test_name_returns_imdb_su`
- `test_search_returns_empty` (imdb.su no tiene búsqueda)
- `test_get_catalog_returns_empty` (imdb.su no tiene catálogo navegable)
- `test_get_details_movie` — mock de api/type返回 `{"type":"movie"}` + mock de title page con HTML que contiene título, año, og:image, og:description
- `test_get_details_series` — mock de api/type返回 `{"type":"tv"}`
- `test_get_details_strips_prefix` — media_id "imdb_su:tt0133093" → extrae tt0133093
- `test_resolve_playback_movie` — retorna `https://player.imdb.su/embed/movie/tt0133093` con protocol="embed"
- `test_resolve_playback_tv` — retorna `https://player.imdb.su/embed/tv/tt6468322/1/1`
- `test_get_seasons_returns_empty`
- `test_get_episodes_returns_empty`
- `test_close` — verifica que client.aclose() se llama

Usar `pytest-httpx` o `respx` para mockear las respuestas HTTP, igual que los tests existentes de cuevana3.

## Qué NO tocar

- No modificar `src/adapters/cuevana3.py`
- No modificar `src/adapters/cuevan_net.py`
- No modificar `src/services/catalog.py`
- No modificar `src/services/cache.py`
- No modificar `src/db/models.py`
- No modificar `src/api/routes.py` (el endpoint nuevo va en su propio archivo)
- No modificar `src/api/xtream.py`, `src/api/m3u.py`, `src/api/enrichment.py`
- No modificar `scripts/populate_catalog.py`
- No tocar tests existentes

## ACEPTACION

```
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python -c "from src.adapters.imdb_su import ImdbSuAdapter; a = ImdbSuAdapter(); print(a.name)"
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python -c "import asyncio; exec(open('/tmp/_imdb_test.py').read())"
cd /home/emon/media-integration-gateway && . .venv/bin/activate && pytest tests/test_imdb_su.py -v
```

## PREMISES

- `src/adapters/base.py:17-47` define la interfaz `MediaProvider` con métodos abstractos: name, search, get_details, get_seasons, get_episodes, resolve_playback, get_catalog
- `src/models/catalog.py:41-66` define `MediaItem` con campos: media_id, title, media_type, year, poster_url, overview, provider, provider_id, external_id, available_languages, director, cast, country, trailer_url, duration, genres, rating
- `src/models/catalog.py:24-31` define `PlaybackDescriptor` con campos: protocol, url, headers, expires_at, subtitles
- `src/models/catalog.py:84-87` define `SearchResult` con campos: items, total, query
- `src/services/cache.py:69-149` define `CatalogCache.save_media(item_data, sources_data)` que crea/actualiza registros en BD
- `src/main.py:70-114` es el bloque lifespan de producción donde se crean adapters y se registra el CatalogService
- `src/api/routes.py:22-24` define `_get_catalog()` como placeholder para inyección de dependencia
- `tests/test_cuevana3.py` usa `pytest-httpx` para mockear respuestas HTTP (patrón de referencia)
- `imdb.su/api/type?id=tt0133093` retorna `{"type":"movie"}` (verificado)
- `imdb.su/api/type?id=tt6468322` retorna `{"type":"tv"}` (verificado)
- `player.imdb.su/embed/movie/tt0133093` carga el player de The Matrix (verificado)
- `player.imdb.su/embed/tv/tt6468322/1/1` carga el player de Money Heist S1E1 (verificado)
- `.fabrica-verify` ejecuta `pytest tests/ -v`
