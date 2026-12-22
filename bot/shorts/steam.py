"""Datos de Steam: buscador de la tienda, fichas, jugadores en directo y juegos más conocidos. Todo sin clave."""

import html
import json
import logging
import re
import time
from dataclasses import dataclass, field

import requests

from bot.shorts.ajustes import DESCRIPTORES_VETADOS, ETIQUETAS_VETADAS, PERMITIDOS, RUTA_JUEGOS_RESERVA

log = logging.getLogger(__name__)

CABECERAS = {"User-Agent": "Mozilla/5.0"}
URL_BUSCADOR = "https://store.steampowered.com/search/results/"
URL_FICHA = "https://store.steampowered.com/api/appdetails"
URL_JUGADORES = "https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/"
URL_STEAMSPY = "https://steamspy.com/api.php"
GENEROS_PROGRAMA = set(range(51, 61))   # utilidades, edición de vídeo, diseño...


@dataclass
class Juego:
    id: int
    nombre: str
    positivas: int = 0          # % de reseñas positivas
    resenas: int = 0
    precio: float | None = None
    original: float | None = None
    descuento: int = 0
    descriptores: set = field(default_factory=set)
    etiquetas: set = field(default_factory=set)
    jugadores: int = 0

    @property
    def apto(self):
        return self.id in PERMITIDOS or not (self.descriptores & DESCRIPTORES_VETADOS or self.etiquetas & ETIQUETAS_VETADAS)


# conexiones reutilizadas: un tráiler son decenas de trozos pequeños y abrir una por trozo tarda más que bajarlo
_sesion = requests.Session()
_sesion.mount("https://", requests.adapters.HTTPAdapter(pool_connections=16, pool_maxsize=48))


def pedir(url, intentos=3, **params):
    """GET con reintentos. Steam responde 429 si se le pide demasiado seguido."""
    for i in range(intentos):
        try:
            r = _sesion.get(url, params=params or None, headers=CABECERAS, timeout=20)
            if r.status_code == 200:
                r.encoding = "utf-8"
                return r
            error = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            error = str(e)[:120]
        if i < intentos - 1:
            time.sleep(2 * (i + 1) if "429" not in error else 15)
    raise RuntimeError(f"{url.split('?')[0]}: {error}")


_EDICION = re.compile(r"\s*[-:–(]*\s*(?:Game of the Year|GOTY|Definitive|Complete|Enhanced|Legendary|Special|Ultimate|"
                      r"Standard|Deluxe|Anniversary|\d{4})\s+Edition\)?$|\s+[-:–—]\s+Remastered$", re.IGNORECASE)


def limpiar_nombre(nombre):
    nombre = re.sub(r"[™®©]|\((?:TM|R)\)", "", html.unescape(nombre or ""))
    nombre = re.sub(r"\s+", " ", nombre).strip()
    return _EDICION.sub("", nombre).strip(" -:–—") or nombre


def _dolares(texto):
    m = re.search(r"\$\s*([\d,]+\.\d\d)", texto or "")
    return float(m.group(1).replace(",", "")) if m else None


def buscar(paginas=1, **filtros):
    """Buscador de la tienda (precios en USD). Devuelve solo juegos aptos."""
    juegos, vistos = [], set()
    for pagina in range(paginas):
        params = {"query": "", "start": pagina * 50, "count": 50, "infinite": 1, "json": 1, "cc": "us", "l": "english",
                  "category1": 998, "ndl": 1, **filtros}
        cuerpo = pedir(URL_BUSCADOR, **params).json().get("results_html") or ""
        filas = re.findall(r'<a href="https://store\.steampowered\.com/app/.*?</a>', cuerpo, re.DOTALL)
        for fila in filas:
            def uno(patron):
                m = re.search(patron, fila, re.DOTALL)
                return html.unescape(m.group(1)) if m else ""
            appid = uno(r'data-ds-appid="(\d+)"')
            if not appid or appid in vistos:
                continue
            vistos.add(appid)
            notas = re.search(r"(\d+)% of the ([\d,]+) user reviews", uno(r'data-tooltip-html="([^"]*)"'))
            texto_precio = uno(r'discount_final_price[^>]*>([^<]*)')
            j = Juego(int(appid), limpiar_nombre(uno(r'class="title">([^<]*)')),
                      positivas=int(notas.group(1)) if notas else 0,
                      resenas=int(notas.group(2).replace(",", "")) if notas else 0,
                      precio=0.0 if "free" in texto_precio.lower() else _dolares(texto_precio),
                      original=_dolares(uno(r'discount_original_price[^>]*>([^<]*)')),
                      descuento=int(uno(r'data-discount="(\d+)"') or 0),
                      descriptores={int(x) for x in re.findall(r"\d+", uno(r'data-ds-descids="\[([^\]]*)'))},
                      etiquetas={int(x) for x in re.findall(r"\d+", uno(r'data-ds-tagids="\[([^\]]*)'))})
            if j.apto:
                juegos.append(j)
        if len(filas) < 40:
            break
    return juegos


_fichas = {}


def ficha(appid):
    """Ficha de la tienda en español latino, o None si no es un juego apto con material."""
    if appid not in _fichas:
        datos = (pedir(URL_FICHA, appids=appid, l="latam", cc="us").json() or {}).get(str(appid)) or {}
        _fichas[appid] = datos.get("data") if datos.get("success") else None
    d = _fichas[appid]
    if not d or d.get("type") != "game":
        return None
    generos = {int(g["id"]) for g in d.get("genres") or [] if str(g.get("id", "")).isdigit()}
    avisos = {int(x) for x in (d.get("content_descriptors") or {}).get("ids") or []}
    if generos & GENEROS_PROGRAMA or (appid not in PERMITIDOS and avisos & DESCRIPTORES_VETADOS):
        return None
    return d if d.get("movies") or d.get("screenshots") else None


def jugadores_ahora(appid):
    try:
        return int(pedir(URL_JUGADORES, appid=appid).json()["response"].get("player_count") or 0)
    except Exception as e:
        log.debug(f"Sin jugadores de {appid}: {e}")
        return 0


def _de_steamspy(d):
    pos, neg = int(d.get("positive") or 0), int(d.get("negative") or 0)
    return Juego(int(d["appid"]), limpiar_nombre(d.get("name")), positivas=round(100 * pos / max(1, pos + neg)),
                 resenas=pos + neg, jugadores=int(d.get("ccu") or 0))


def juegos_conocidos(minimo=25_000):
    """Los juegos con más reseñas de Steam, de más a menos conocido."""
    try:
        crudo = list(pedir(URL_STEAMSPY, request="all", page=0).json().values())
        if len(crudo) < 500:
            raise RuntimeError(f"solo {len(crudo)} juegos")
    except Exception as e:
        log.warning(f"SteamSpy no responde ({e}): uso la lista guardada.")
        with open(RUTA_JUEGOS_RESERVA, encoding="utf-8") as f:
            crudo = json.load(f)
    juegos = [j for j in map(_de_steamspy, crudo) if j.resenas >= minimo and j.nombre]
    return sorted(juegos, key=lambda j: -j.resenas)


def franquicia(nombre):
    """'Portal 2' y 'Portal' -> 'portal'. Para no poner dos juegos de la misma saga en un vídeo."""
    palabras = [p for p in re.sub(r"[^a-z0-9 ]", "", nombre.lower()).split() if p not in ("the", "a", "of")]
    return " ".join(palabras[:2]) if palabras and len(palabras[0]) <= 4 else (palabras[0] if palabras else nombre.lower())


_ESPANOL = {"de", "la", "el", "los", "las", "un", "una", "en", "y", "que", "con", "tu", "por", "para", "del", "al", "es", "se"}
# frases de tienda que no cuentan de qué va el juego
_RECLAMO = re.compile(r"\b(demo|descarga|descárgalo|compra|también incluye|paquete|disponible|edición|actualización|premi|galardonad|lista de deseados|"
                      r"aclamad|temporada|dlc|expansión|reseña|vendid|secuela|remaster)", re.IGNORECASE)
_INGLES = {"the", "and", "of", "your", "you", "with", "is", "in", "to", "an", "for", "from"}


def descripcion_es(d, nombre, maximo=150):
    """Primera frase de la descripción oficial en español, sin el título del juego (la voz lo leería en inglés)."""
    texto = re.sub(r"<[^>]+>", " ", html.unescape(d.get("short_description") or ""))
    texto = re.sub(r"\s+", " ", re.sub(r"[™®©\"“”«»]", "", texto)).strip()
    for original in sorted({limpiar_nombre(d.get("name")), nombre}, key=len, reverse=True):
        texto = re.sub(re.escape(original), "este juego", texto, flags=re.IGNORECASE)
    texto = re.sub(r"\beste juego es (un|una|el|la)\b", r"\1", texto, flags=re.IGNORECASE)
    palabras = re.findall(r"[a-záéíóúñ]+", texto.lower())
    if sum(p in _ESPANOL for p in palabras) < 3 or sum(p in _INGLES for p in palabras) > 1:
        return ""
    for frase in re.split(r"(?<=[.!?])\s+", texto):
        frase = frase.strip()
        if 35 <= len(frase) <= maximo and not _RECLAMO.search(frase):
            i = 1 if frase[0] in "¡¿" else 0
            frase = frase[:i] + frase[i].upper() + frase[i + 1:]
            return frase if frase[-1] in ".!?" else frase + "."
    return ""


def ram_minima(d):
    """GB de RAM de los requisitos mínimos, o None."""
    req = d.get("pc_requirements")
    texto = re.sub(r"<[^>]+>", " ", (req.get("minimum") or "") if isinstance(req, dict) else "")
    m = re.search(r"(?:Memoria|Memory)\s*:?\s*([\d.,]+)\s*(GB|MB)", texto, re.IGNORECASE)
    if not m:
        return None
    cantidad = float(m.group(1).replace(",", "."))
    return cantidad / 1024 if m.group(2).upper() == "MB" else cantidad
