<!-- spec:52796393ed4087e4ba6862800ea83f7c -->
# ENCARGO: Implementación de Adapter imdb_su y Endpoint POST /api/v1/media

## REGLAS OBLIGATORIAS DE EJECUCIÓN
- Leer cada archivo antes de editarlo y tocar SOLO lo necesario.
- NO reescribir archivos enteros existentes: reescribir reintroduce fallos ya corregidos.
- No aprovechar para mejorar ni reorganizar nada más.
- Cada paso debe dejar el proyecto COMPILANDO y con la suite de pruebas en VERDE (`pytest`).

---

## PASO 1: Crear el adapter ImdbSuAdapter y sus pruebas unitarias

### Archivos involucrados
- `src/adapters/imdb_su.py` (nuevo)
- `tests/test_imdb_su.py` (nuevo)

### Objetivo
Implementar `ImdbSuAdapter` heredando de `MediaProvider` (`src/adapters/base.py`) para interactuar con `https://imdb.su` y `https://player.imdb.su`, junto con sus pruebas completas mockeadas con `pytest-httpx`.

### Qué debe quedar en `src/adapters/imdb_su.py`
1. **Imports necesarios:**
   - `re`, `typing.Optional`
   - `bs4.BeautifulSoup`
   - `httpx`
   - `src.adapters.base.MediaProvider`
   - `src.models.catalog.Episode`, `MediaItem`, `MediaType`, `PlaybackDescriptor`, `SearchResult`, `Season`
2. **Clase `ImdbSuAdapter(MediaProvider)`:**
   - Atributos de clase:
     - `BASE_URL: str = "https://imdb.su"`
     - `PLAYER_URL: str = "https://player.imdb.su"`
   - `__init__(self, base_url: str = "https://imdb.su", player_url: str = "https://player.imdb.su")`:
     - Inicializar `self._base = base_url.rstrip("/")`
     - Inicializar `self._player = player_url.rstrip("/")`
     - Inicializar `self._client = httpx.AsyncClient(base_url=self._base, follow_redirects=True, timeout=15.0, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36", "Accept-Language": "es-ES,es;q=0.9"})`
   - `@property def name(self) -> str`:
     - Retorna `"imdb_su"`
   - `async def search(self, query: str) -> SearchResult`:
     - imdb.su no tiene búsqueda pública. Retorna `SearchResult(items=[], total=0, query=query)`.
   - `async def get_catalog(self, category: Optional[str] = None) -> list[MediaItem]`:
     - imdb.su no tiene catálogo navegable. Retorna `[]`.
   - `async def get_seasons(self, media_id: str) -> list[Season]`:
     - Retorna `[]`.
   - `async def get_episodes(self, media_id: str, season_number: int) -> list[Episode]`:
     - Retorna `[]`.
   - `async def resolve_playback(self, media_id: str) -> PlaybackDescriptor`:
     - Extraer `tt_id`: si empieza por `"imdb_su:"`, quitar el prefijo.
     - Determinar tipo llamando a `GET {self._base}/api/type?id={tt_id}`:
       - Si la respuesta es status 200 y el JSON tiene `{"type": "tv"}`, es serie; en cualquier otro caso o fallo, asumir película.
     - Si es tv: `url = f"{self._player}/embed/tv/{tt_id}/1/1"`
     - Si es movie: `url = f"{self._player}/embed/movie/{tt_id}"`
     - Retornar `PlaybackDescriptor(protocol="embed", url=url, headers={"Referer": f"{self._player}/"})`.
   - `async def get_details(self, media_id: str) -> MediaItem`:
     - Extraer `tt_id`: si empieza por `"imdb_su:"`, quitar el prefijo.
     - Consultar tipo en `GET {self._base}/api/type?id={tt_id}`:
       - Si status 200 y JSON `type == "tv"` -> `media_type = MediaType.SERIES`, sino `MediaType.MOVIE`.
     - Consultar página HTML en `GET {self._base}/title/{tt_id}/`:
       - Si `resp.status_code == 404`, levantar `httpx.HTTPStatusError` (o excepción adecuada para señalar no encontrado).
       - Si no es 200, llamar `resp.raise_for_status()`.
     - Parsear con `BeautifulSoup(resp.text, "html.parser")`:
       - Título: buscar `soup.find("h1")` o `soup.title`; extraer texto limpio. Si no existe, usar `tt_id`.
       - Año: buscar en el texto con regex `r"\b(19\d\d|20\d\d)\b"`. Si hay coincidencia convertir a `int`, sino `None`.
       - Poster: buscar `soup.find("meta", property="og:image")`; tomar atributo `content` si existe.
       - Sinopsis / Overview: buscar `soup.find("meta", property="og:description")` y tomar `content`; si no, buscar el primer `<p>` dentro de `<article>` o primer `<p>` relevante del body.
     - Retornar `MediaItem`:
       - `media_id=f"imdb_su:{tt_id}"`
       - `provider="imdb_su"`
       - `provider_id=tt_id`
       - `external_id=tt_id`
       - `title=title`
       - `media_type=media_type`
       - `year=year`
       - `poster_url=poster`
       - `overview=overview`
       - `available_languages=["es"]`
   - `async def close(self) -> None`:
     - Ejecutar `await self._client.aclose()`.

### Qué debe quedar en `tests/test_imdb_su.py`
Pruebas con `pytest` y `pytest_httpx` que validen:
1. `test_name_returns_imdb_su`: verifica que `adapter.name == "imdb_su"`.
2. `test_search_returns_empty`: verifica que `await adapter.search("matrix")` retorna `SearchResult` con items vacíos.
3. `test_get_catalog_returns_empty`: verifica que `await adapter.get_catalog()` retorna lista vacía.
4. `test_get_seasons_returns_empty`: verifica lista vacía.
5. `test_get_episodes_returns_empty`: verifica lista vacía.
6. `test_get_details_movie`: mock de `/api/type?id=tt0133093` retornando `{"type": "movie"}` y `/title/tt0133093/` con HTML conteniendo `<h1>The Matrix</h1>`, texto con año `1999`, meta `og:image` y meta `og:description`. Verifica campos de `MediaItem`.
7. `test_get_details_series`: mock de `/api/type?id=tt6468322` retornando `{"type": "tv"}` y página HTML. Verifica `MediaType.SERIES`.
8. `test_get_details_strips_prefix`: llamar con `"imdb_su:tt0133093"` y verificar que consulta `/title/tt0133093/`.
9. `test_resolve_playback_movie`: mock de `/api/type?id=tt0133093` retornando `{"type": "movie"}`. Verifica URL `https://player.imdb.su/embed/movie/tt0133093` y protocolo `"embed"`.
10. `test_resolve_playback_tv`: mock de `/api/type?id=tt6468322` retornando `{"type": "tv"}`. Verifica URL `https://player.imdb.su/embed/tv/tt6468322/1/1`.
11. `test_close`: verifica que `await adapter.close()` cierra el cliente httpx sin errores.

---

## PASO 2: Crear el endpoint POST /api/v1/media y sus pruebas

### Archivos involucrados
- `src/api/media_add.py` (nuevo)
- `tests/test_media_add.py` (nuevo)

### Objetivo
Crear el router FastAPI en `src/api/media_add.py` con el endpoint `POST /api/v1/media` para dar de alta títulos individuales por TT ID en el catálogo y persistirlos en la base de datos vía `CatalogCache`.

### Qué debe quedar en `src/api/media_add.py`
1. **Imports:**
   - `re`, `json`
   - `fastapi.APIRouter`, `fastapi.Depends`, `fastapi.HTTPException`, `fastapi.status`
   - `httpx`
   - `src.api.routes._get_catalog`
   - `src.models.catalog.MediaItem`
   - `src.services.catalog.CatalogService`
2. **Definición de Router:**
   - `router = APIRouter(prefix="/api/v1", tags=["media"])`
3. **Endpoint `POST /media` (status 201):**
   ```python
   @router.post("/media", status_code=status.HTTP_201_CREATED, response_model=MediaItem)
   async def add_media(
       body: dict,
       catalog: CatalogService = Depends(_get_catalog),
   ):
   ```
   - **Validación de `provider`:**
     - Debe existir en `body` y ser exactamente `"imdb_su"`. Si no, lanzar `HTTPException(status_code=400, detail="Provider no soportado. Use: imdb_su")`.
   - **Validación de `tt_id`:**
     - Debe existir en `body` y coincidir con la expresión regular `r"^tt\d+$"`. Si no, lanzar `HTTPException(status_code=400, detail="TT ID inválido: debe ser formato tt seguido de dígitos")`.
   - **Obtener provider:**
     - `adapter = catalog.get_provider(provider)`. Si no existe en el catálogo, lanzar `HTTPException(status_code=400, detail=f"Provider no registrado: {provider}")`.
   - **Obtener detalles del adapter:**
     - En bloque `try/except`:
       - Llamar `item = await adapter.get_details(f"{provider}:{tt_id}")`
     - Si `httpx.HTTPStatusError` con status 404 o `item is None`, lanzar `HTTPException(status_code=404, detail=f"Contenido no encontrado: {tt_id}")`.
     - Si ocurre otro error inesperado, registrar y lanzar `HTTPException(status_code=500, detail=str(exc))`.
   - **Persistir en base de datos si `catalog.cache` está configurado:**
     - Si `catalog.cache is not None`:
       - Preparar `item_data`:
         - `"title"`: `item.title`
         - `"original_title"`: `item.title`
         - `"media_type"`: `item.media_type.value`
         - `"year"`: `item.year`
         - `"synopsis"`: `item.overview`
         - `"poster_url"`: `item.poster_url`
         - `"genres"`: `json.dumps(item.genres or [])`
       - Preparar `sources_data`:
         - `[{"provider": provider, "url": tt_id, "quality": "auto", "language": "es"}]`
       - Ejecutar `await catalog.cache.save_media(item_data, sources_data)`.
   - Retornar `item`.

### Qué debe quedar en `tests/test_media_add.py`
Pruebas usando `TestClient` o `AsyncClient` de FastAPI / httpx:
1. `test_add_media_invalid_provider`: POST `{"tt_id": "tt0133093", "provider": "otro"}` -> status 400.
2. `test_add_media_invalid_tt_id`: POST `{"tt_id": "12345", "provider": "imdb_su"}` -> status 400.
3. `test_add_media_not_found`: mock de adapter que levanta error 404 -> endpoint responde status 404.
4. `test_add_media_success`: mock de adapter que retorna un `MediaItem` válido y mock de `catalog.cache.save_media` -> endpoint responde status 201 y el payload coincide con el `MediaItem`.

---

## PASO 3: Registrar ImdbSuAdapter y media_add router en `src/main.py`

### Archivos involucrados
- `src/main.py`

### Objetivo
Registrar el nuevo `ImdbSuAdapter` en el ciclo de vida de producción de FastAPI y conectar `media_add_router` a la aplicación.

### Qué tocar en `src/main.py`
1. **Nuevos imports en la cabecera:**
   ```python
   from src.adapters.imdb_su import ImdbSuAdapter
   from src.api.media_add import router as media_add_router
   ```
2. **En la función `lifespan` (bloque de producción `else:`):**
   - Instanciar el adapter: `imdb_su = ImdbSuAdapter()`
   - Incluir `imdb_su` en la lista de providers de `CatalogService`:
     ```python
     CatalogService(
         providers=[adapter, cuevan_net, imdb_su],
         cache=CatalogCache(db),
     )
     ```
   - En el bloque de cierre (shutdown) tras `yield`:
     - Agregar `await imdb_su.close()` después de `await cuevan_net.close()`.
3. **Registro del router:**
   - Agregar `app.include_router(media_add_router)` junto a los demás `app.include_router(...)`.
4. **Verificación:**
   - Comprobar que no se alteren configuraciones existentes ni otros routers.
   - Ejecutar toda la suite de pruebas del repositorio: `pytest tests/ -v`.

---

ACEPTACION
test -f src/adapters/imdb_su.py
test -f src/api/media_add.py
test -f tests/test_imdb_su.py
test -f tests/test_media_add.py
grep -q "class ImdbSuAdapter(MediaProvider):" src/adapters/imdb_su.py
grep -q "https://player.imdb.su" src/adapters/imdb_su.py
grep -q 'router = APIRouter(prefix="/api/v1"' src/api/media_add.py
grep -q '@router.post("/media"' src/api/media_add.py
grep -q "from src.adapters.imdb_su import ImdbSuAdapter" src/main.py
grep -q "from src.api.media_add import router as media_add_router" src/main.py
grep -q "app.include_router(media_add_router)" src/main.py
python3 -c "from src.adapters.imdb_su import ImdbSuAdapter; a = ImdbSuAdapter(); assert a.name == 'imdb_su'"
python3 -c "from src.main import app; paths = [r.path for r in app.routes]; assert '/api/v1/media' in paths"
pytest tests/test_imdb_su.py -v
pytest tests/test_media_add.py -v
pytest tests/ -v

PREMISES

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
A el troceo de arriba lo hizo el planificador sobre el arbol REAL del repo
