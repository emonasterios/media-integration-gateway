# Encargo: Agregar resolver on-demand para player.imdb.su en video_resolver.py

## QUÉ HACER

1. En `src/services/video_resolver.py`, línea ~43 (tras `MORENCIUS_DOMAINS`), agregar:
```python
IMDB_SU_DOMAINS = (
    "player.imdb.su",
)
```

2. En la clase `VideoResolver`, después del método `resolve_morencius` (aprox línea 471), agregar:
```python
    @staticmethod
    def is_imdb_su(url: str) -> bool:
        """Verifica si la URL pertenece a player.imdb.su."""
        url_lower = url.lower()
        return any(domain in url_lower for domain in IMDB_SU_DOMAINS)

    async def resolve_imdb_su(self, embed_url: str) -> Optional[PlaybackDescriptor]:
        """
        Resuelve la URL de embed de player.imdb.su a una URL de video directa (HLS/MP4).

        Flujo:
        1. GET a la embed page (ej: https://player.imdb.su/embed/movie/tt32213169/)
           → obtiene cookie de sesión `streamembed_session` (validez 7 días)
        2. POST/GET a va_src.php con la cookie y parámetros id, type
           → devuelve JSON con streams (HLS m3u8 y/o MP4)
        3. Validar y retornar el mejor stream
        """
        import urllib.parse

        # Extraer tt_id y type del embed URL
        # Formatos: /embed/movie/tt{ID}/ o /embed/tv/tt{ID}/S/E
        tt_id = None
        media_type = "movie"
        if "/embed/movie/" in embed_url:
            match = re.search(r"/embed/movie/(tt\d+)/", embed_url)
            if match:
                tt_id = match.group(1)
                media_type = "movie"
        elif "/embed/tv/" in embed_url:
            match = re.search(r"/embed/tv/(tt\d+)/", embed_url)
            if match:
                tt_id = match.group(1)
                media_type = "tv"

        if not tt_id:
            logger.debug("No se pudo extraer tt_id de %s", embed_url)
            return None

        # Paso 1: Obtener cookie de sesión visitando la embed page
        try:
            resp = await self._client.get(embed_url)
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Error obteniendo embed page %s: %s", embed_url, e)
            return None

        # Extraer cookie streamembed_session
        cookies = self._client.cookies
        session_cookie = None
        for cookie in cookies:
            if cookie.name == "streamembed_session":
                session_cookie = cookie.value
                break

        if not session_cookie:
            logger.debug("No se encontró cookie streamembed_session en %s", embed_url)
            return None

        # Paso 2: Llamar a va_src.php con la cookie
        va_src_url = "https://player.imdb.su/va_src.php"
        params = {
            "id": tt_id,
            "type": media_type,
        }
        headers = {
            "Referer": embed_url,
            "Cookie": f"streamembed_session={session_cookie}",
            "X-Requested-With": "XMLHttpRequest",
        }

        try:
            va_resp = await self._client.get(va_src_url, params=params, headers=headers)
            va_resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.warning("Error en va_src.php %s: %s", va_src_url, e)
            return None

        try:
            data = va_resp.json()
        except Exception as e:
            logger.warning("Respuesta no-JSON de va_src.php: %s", e)
            return None

        # Paso 3: Extraer streams del JSON
        # Estructura esperada: {"streams": [{"file": "url", "type": "hls/mp4", "label": "..."}, ...]}
        streams = data.get("streams", [])
        if not streams:
            logger.debug("No hay streams en respuesta va_src.php para %s", tt_id)
            return None

        # Preferir: HLS (m3u8) > MP4 directo
        best_url = None
        best_protocol = None
        for stream in streams:
            file_url = stream.get("file", "")
            stream_type = stream.get("type", "").lower()
            if not file_url:
                continue
            if stream_type == "hls" or file_url.endswith(".m3u8"):
                best_url = file_url
                best_protocol = "hls"
                break  # HLS preferido
            elif stream_type == "mp4" or file_url.endswith(".mp4"):
                if not best_url:  # Solo si no hay HLS
                    best_url = file_url
                    best_protocol = "mp4"

        if not best_url:
            logger.debug("No se encontró stream válido en %s", tt_id)
            return None

        # Paso 4: Validar URL
        valid = await self._validate_video_url(best_url, {"Referer": "https://player.imdb.su/"})
        if not valid:
            logger.warning("URL de imdb.su no válida: %s", best_url[:100])
            return None

        logger.info("imdb.su resuelto: %s → %s", embed_url, best_url[:100])
        return PlaybackDescriptor(
            protocol=best_protocol,
            url=best_url,
            headers={"Referer": "https://player.imdb.su/"},
        )
```

3. En `src/adapters/cuevana3.py`, en el método `resolve_playback` (aprox línea 300-350), agregar llamada al resolver imdb_su cuando el dominio coincida (buscar donde se llaman `resolve_doodstream`, `resolve_voe`, etc. y agregar `elif VideoResolver.is_imdb_su(embed_url): return await resolver.resolve_imdb_su(embed_url)`).

## NO TOCAR

- src/models/
- tests/
- scripts/
- alembic/
- Dockerfile

## ACEPTACION

cd /home/emon/media-integration-gateway && . .venv/bin/activate && pytest tests/ -v
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python3 -c "
import asyncio, sys
sys.path.insert(0, '.')
from src.services.video_resolver import VideoResolver
async def test():
    r = VideoResolver()
    # Verificar que el método existe
    assert hasattr(r, 'is_imdb_su'), 'falta is_imdb_su'
    assert hasattr(r, 'resolve_imdb_su'), 'falta resolve_imdb_su'
    # Test estático
    assert r.is_imdb_su('https://player.imdb.su/embed/movie/tt32213169/') == True
    assert r.is_imdb_su('https://player.imdb.su/embed/tv/tt123456/1/1') == True
    assert r.is_imdb_su('https://doodstream.com/e/abc') == False
    print('OK métodos estáticos')
asyncio.run(test())
"
cd /home/emon/media-integration-gateway && . .venv/bin/activate && python3 -c "
import sys
sys.path.insert(0, '.')
from src.adapters.cuevana3 import Cuevana3Adapter
import inspect
src = inspect.getsource(Cuevana3Adapter.resolve_playback)
assert 'is_imdb_su' in src or 'resolve_imdb_su' in src, 'adapter no llama al resolver imdb_su'
print('OK adapter integra resolver')
"

## PREMISES

- video_resolver.py:507 líneas, clase VideoResolver con métodos resolve_doodstream, resolve_voe, resolve_streamtape, resolve_morencius
- video_resolver.py:43-46 MORENCIUS_DOMAINS definida, patrón para dominios
- video_resolver.py:380-383 is_morencius static method
- video_resolver.py:385-471 resolve_morencius implementación completa
- imdb_su.py:44-58 resolve_playback devuelve embed URL con protocol="embed"
- imdb.su flujo confirmado: embed page → cookie streamembed_session (7 días) → va_src.php?id=tt{ID}&type=movie|tv → JSON streams
- Embed URL de prueba funcional: https://player.imdb.su/embed/movie/tt32213169/
- .fabrica-verify ejecuta pytest tests/ -v
- .fabrica-aceptacion ejecuta pytest -q tests/test_xtream.py -k 'reads_database'