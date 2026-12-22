"""Clips de gameplay sacados del tráiler oficial de Steam de cada juego.

Como cada clip sale de la ficha de su juego, no puede aparecer nada que no sea ese juego. Se analiza el tráiler en
pequeño y se eligen los trozos con más acción y sin carteles: ni logos, ni pantallas negras, ni texto.
"""

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from queue import Queue
from urllib.parse import urljoin

import numpy as np

from bot.shorts.ajustes import FPS
from bot.shorts.ffmpeg import ejecutar
from bot.shorts.steam import pedir

log = logging.getLogger(__name__)

SEG_VENTANA = 2.6          # un corte cada 2,6 s: ritmo de Short
FPS_ANALISIS = 4
W_AN, H_AN = 214, 120      # 640x360 entre 3
MAX_TRAILER = 100          # segundos de tráiler que se analizan
MAX_TEXTO = 0.035          # parte del fotograma ocupada por texto a partir de la cual es un cartel
LECTORES = 3               # lectores de texto en paralelo


# ---- Descarga (HLS) ----
def _variantes(url_maestra):
    """[(alto, url)] de menor a mayor calidad."""
    lineas = pedir(url_maestra).text.splitlines()
    salida = []
    for i, linea in enumerate(lineas[:-1]):
        m = re.search(r"RESOLUTION=\d+x(\d+)", linea)
        if linea.startswith("#EXT-X-STREAM-INF") and m:
            salida.append((int(m.group(1)), urljoin(url_maestra, lineas[i + 1])))
    return sorted(salida)


def _segmentos(url):
    """(url de inicialización, [(inicio, duración, url)])."""
    inicio, t, dur, segmentos = None, 0.0, 0.0, []
    for linea in pedir(url).text.splitlines():
        if linea.startswith("#EXT-X-MAP"):
            inicio = urljoin(url, re.search(r'URI="([^"]+)"', linea).group(1))
        elif linea.startswith("#EXTINF"):
            dur = float(re.search(r"#EXTINF:([\d.]+)", linea).group(1))
        elif linea and not linea.startswith("#"):
            segmentos.append((t, dur, urljoin(url, linea)))
            t += dur
    return inicio, segmentos


def _bajar(url_variante, ruta, desde=0.0, hasta=1e9):
    """Descarga solo los segmentos que cubren [desde, hasta]. Devuelve el segundo en el que empieza el archivo."""
    cabecera, segmentos = _segmentos(url_variante)
    elegidos = [s for s in segmentos if s[0] < hasta and s[0] + s[1] > desde]
    if not elegidos:
        raise RuntimeError("tráiler sin segmentos")
    with ThreadPoolExecutor(6) as ex:
        trozos = list(ex.map(lambda u: pedir(u).content, ([cabecera] if cabecera else []) + [s[2] for s in elegidos]))
    with open(ruta, "wb") as f:
        f.writelines(trozos)
    return elegidos[0][0]


# ---- Texto en pantalla ----
@lru_cache(maxsize=1)
def _lectores():
    from rapidocr_onnxruntime import RapidOCR
    cola = Queue()
    for _ in range(LECTORES):
        lector = RapidOCR()
        for op in lector.text_detector.preprocess_op:   # por defecto amplía la imagen al doble y tarda cuatro veces más
            if hasattr(op, "limit_side_len"):
                op.limit_side_len, op.limit_type = 640, "max"
        cola.put(lector)
    return cola


def ocr_disponible():
    try:
        _lectores()
        return True
    except Exception as e:
        log.warning(f"Sin lector de texto (rapidocr): {str(e)[:120]}")
        return False


def leer_texto(img):
    """(texto en minúsculas, parte de la imagen que ocupa, si hay subtítulos)."""
    cola = _lectores()
    lector = cola.get()
    try:
        resultado, _ = lector(img)
    finally:
        cola.put(lector)
    alto, ancho = img.shape[:2]
    texto, area, subtitulos = [], 0.0, False
    for caja, palabra, _ in resultado or []:
        xs, ys = [p[0] for p in caja], [p[1] for p in caja]
        area += (max(xs) - min(xs)) * (max(ys) - min(ys))
        texto.append(palabra)
        if max(xs) - min(xs) > 0.4 * ancho:   # una frase que cruza la pantalla es un cartel aunque la letra sea fina
            area += alto * ancho
        cx, cy = (min(xs) + max(xs)) / 2 / ancho, (min(ys) + max(ys)) / 2 / alto
        subtitulos |= len(palabra) >= 4 and cy > 0.72 and 0.3 < cx < 0.7
    return " ".join(texto).lower(), area / (alto * ancho), subtitulos


def delata(texto, nombre):
    """¿Se lee el título del juego? 'eldenring' delata a ELDEN RING."""
    junto = re.sub(r"[^a-z0-9]", "", texto)
    palabras = [p for p in re.findall(r"[a-z0-9]+", nombre.lower()) if len(p) >= 4]
    completo = re.sub(r"[^a-z0-9]", "", nombre.lower())
    return (len(completo) >= 3 and completo in junto) or any(p in junto for p in palabras)


# ---- Elección de los mejores trozos ----
def _orden_trailers(peliculas):
    """Primero los de gameplay y los principales; al final los de premios, avances, DLC y entrevistas."""
    def nota(par):
        i, m = par
        n = (m.get("name") or "").lower()
        return (-3 * ("gameplay" in n) - ("launch" in n or "official" in n) - bool(m.get("highlight")) + 0.3 * i
                + 3 * any(p in n for p in ("accolade", "teaser", "cinematic", "dev", "award", "review", "live action", "cgi"))
                + 2 * any(p in n for p in ("dlc", "pack", "expansion", "season", "update", "event", "bundle", "edition", "collab")))
    return [m for _, m in sorted(enumerate(m for m in peliculas if m.get("hls_h264")), key=nota)]


def _puntuar(cuadros):
    """Nota de cada ventana del tráiler: movimiento, contraste y color. Las que tocan un fotograma vacío no valen."""
    gris = cuadros.astype(np.float32).mean(axis=3)
    brillo, contraste = gris.mean(axis=(1, 2)), gris.std(axis=(1, 2))
    color = (cuadros.max(axis=3).astype(np.float32) - cuadros.min(axis=3)).mean(axis=(1, 2))
    movimiento = np.concatenate([[0], np.abs(np.diff(gris, axis=0)).mean(axis=(1, 2))])
    quemado, negro = (gris > 238).mean(axis=(1, 2)), (gris < 14).mean(axis=(1, 2))
    # fundidos, pantallas lisas y fogonazos: ahí no se ve el juego
    vacio = (brillo < 26) | (brillo > 225) | (contraste < 20) | (quemado > 0.28) | (negro > 0.72)
    n, largo = len(cuadros), int(round(SEG_VENTANA * FPS_ANALISIS))
    notas = []
    for i in range(int(n * 0.07), int(n * 0.86) - largo):
        v = slice(i, i + largo + 1)
        if vacio[v].any():
            continue
        cortes = int((movimiento[v] > 45).sum())   # un montaje frenético marea y no deja ver el juego
        notas.append((np.clip(movimiento[v], 0, 22).mean() * 1.6 + contraste[v].mean() * 0.35 + color[v].mean() * 0.3
                      + min(brillo[v].mean(), 90) * 0.12 - 40 * quemado[v].mean() - 18 * negro[v].mean() - 5 * max(0, cortes - 1), i / FPS_ANALISIS))
    return sorted(notas, reverse=True)


def _centro_accion(cuadros, inicio, ratio):
    """Centro horizontal (0-1) de lo que se mueve, para que el recorte vertical no lo deje fuera."""
    i = int(inicio * FPS_ANALISIS)
    v = cuadros[i:i + int(SEG_VENTANA * FPS_ANALISIS) + 1].astype(np.float32).mean(axis=3)
    energia = np.abs(np.diff(v, axis=0)).mean(axis=(0, 1)) + 0.5
    centro = float((energia ** 2 * np.arange(W_AN)).sum() / (energia ** 2).sum()) / W_AN
    medio = min(0.5, ratio * H_AN / W_AN / 2)
    return min(1 - medio, max(medio, 0.5 + (centro - 0.5) * 0.7))


def _limpio(cuadro, nombre, ocultar_titulo):
    texto, area, subtitulos = leer_texto(cuadro[:, :, ::-1])
    return area <= MAX_TEXTO and not subtitulos and not (ocultar_titulo and delata(texto, nombre))


def _sin_bandas(cuadros, inicio):
    """(arriba, alto) de la imagen útil, de 0 a 1: muchos tráileres llevan bandas negras de cine."""
    i = int(inicio * FPS_ANALISIS)
    filas = cuadros[i:i + int(SEG_VENTANA * FPS_ANALISIS) + 1].max(axis=(0, 2, 3)) > 24
    if not filas.any():
        return 0.0, 1.0
    arriba, abajo = int(filas.argmax()), int(filas[::-1].argmax())
    if arriba < 4 or abajo < 4 or arriba + abajo > H_AN * 0.4:   # no son bandas de cine
        return 0.0, 1.0
    return (arriba + 1) / H_AN, (H_AN - arriba - abajo - 2) / H_AN


def _visible(cuadros, inicio, ratio):
    """(x0, x1, y0, y1), de 0 a 1: la parte del tráiler que queda dentro del recorte."""
    x, (y, h) = _centro_accion(cuadros, inicio, ratio), _sin_bandas(cuadros, inicio)
    ancho = min(1.0, ratio * h * H_AN / W_AN)
    x0 = min(1 - ancho, max(0.0, x - ancho / 2))
    return x0, x0 + ancho, y, y + h


def _recortar(cuadro, visible, margen=0.03):
    """Lo que se verá del fotograma, con un poco de margen para no partir las palabras del borde."""
    alto, ancho = cuadro.shape[:2]
    x0, x1, y0, y1 = visible
    return cuadro[int(y0 * alto):int(np.ceil(y1 * alto)), int(max(0, x0 - margen) * ancho):int(np.ceil(min(1, x1 + margen) * ancho))]


def crear_clip(ficha, nombre, duracion, ancho, alto, ruta, ocultar_titulo=False):
    """Monta en `ruta` un clip de `duracion` s y ancho x alto. Devuelve False si ningún tráiler sirve."""
    necesarios = max(1, int(np.ceil(duracion / SEG_VENTANA - 0.05)))
    base = os.path.splitext(ruta)[0]
    for pelicula in _orden_trailers(ficha.get("movies") or [])[:2]:
        try:
            variantes = _variantes(pelicula["hls_h264"])
            pequeno = f"{base}_an.mp4"
            _bajar(variantes[0][1], pequeno, 0, MAX_TRAILER)
            crudo = ejecutar("-i", pequeno, "-vf", f"fps={FPS_ANALISIS},scale=640:360", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
            grandes = np.frombuffer(crudo, np.uint8).reshape(-1, 360, 640, 3)
            cuadros = grandes[:, ::3, ::3]   # para medir no hace falta más
            elegidas, probadas, ratio = [], 0, ancho / alto
            for _, t in _puntuar(cuadros):
                if len(elegidas) == necesarios or probadas >= 10:
                    break
                if any(abs(t - e) < SEG_VENTANA + 0.3 for e in elegidas):
                    continue
                probadas += 1
                i, paso = int(t * FPS_ANALISIS), int(SEG_VENTANA * FPS_ANALISIS)
                visible = _visible(cuadros, t, ratio)   # solo molesta el texto que se vaya a ver
                if all(_limpio(_recortar(grandes[min(k, len(grandes) - 1)], visible), nombre, ocultar_titulo)
                       for k in (i + paso // 2, i, i + paso, i + paso // 4, i + 3 * paso // 4)):
                    elegidas.append(t)
            if len(elegidas) < necesarios:
                log.debug(f"{nombre}: «{pelicula.get('name')}» solo da {len(elegidas)}/{necesarios} trozos limpios")
                continue
            calidad = next((v for v in variantes if v[0] >= 720 and alto <= 1000), variantes[-1])
            entradas, filtros = [], []
            for k, t in enumerate(elegidas):
                trozo = f"{base}_{k}.mp4"
                origen = _bajar(calidad[1], trozo, t, t + SEG_VENTANA + 0.1)
                x = _centro_accion(cuadros, t, ratio)
                y, h = _sin_bandas(cuadros, t)
                entradas += ["-ss", f"{t - origen:.3f}", "-t", f"{SEG_VENTANA:.3f}", "-i", trozo]
                filtros.append(f"[{k}:v]fps={FPS},crop=iw:ih*{h:.4f}:0:ih*{y:.4f},crop='min(iw,ih*{ratio:.5f})':'min(ih,iw/{ratio:.5f})':"
                               f"'max(0,min(iw-ow,iw*{x:.4f}-ow/2))':'(ih-oh)/2',scale={ancho}:{alto}:flags=lanczos,"
                               f"setsar=1,eq=saturation=1.12:contrast=1.04[v{k}]")
            union = "".join(f"[v{k}]" for k in range(len(elegidas)))
            ejecutar(*entradas, "-filter_complex", ";".join(filtros) + f";{union}concat=n={len(elegidas)}:v=1:a=0[v]",
                     "-map", "[v]", "-t", f"{duracion:.3f}", "-c:v", "libx264", "-preset", "ultrafast", "-crf", 14,
                     "-pix_fmt", "yuv420p", ruta)
            log.debug(f"{nombre}: «{pelicula.get('name')}» en {', '.join(f'{t:.1f}s' for t in elegidas)}")
            return True
        except Exception as e:
            log.debug(f"{nombre}: tráiler descartado ({str(e)[:140]})")
        finally:
            for resto in [f"{base}_an.mp4"] + [f"{base}_{k}.mp4" for k in range(necesarios)]:
                if os.path.exists(resto):
                    os.remove(resto)
    return False


def captura(ficha, nombre, ruta):
    """Guarda una captura oficial en 16:9 sin carteles ni el título. Devuelve False si ninguna sirve."""
    from io import BytesIO

    from PIL import Image
    for s in (ficha.get("screenshots") or [])[1:8]:
        try:
            img = Image.open(BytesIO(pedir(s["path_full"]).content)).convert("RGB")
            mini = np.asarray(img.resize((960, 540)))
            if img.width >= 1280 and mini.mean() > 38 and _limpio(mini, nombre, True):
                img.save(ruta, "JPEG", quality=95)
                return True
        except Exception as e:
            log.debug(f"{nombre}: captura descartada ({str(e)[:100]})")
    return False


def a_vertical(origen, destino):
    """Recorta un clip apaisado a vertical (para fondos desenfocados)."""
    ejecutar("-i", origen, "-vf", "crop=ih*9/16:ih,scale=1080:1920", "-c:v", "libx264", "-preset", "ultrafast", "-crf", 20,
             "-pix_fmt", "yuv420p", destino)
