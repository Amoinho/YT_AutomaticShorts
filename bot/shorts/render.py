"""Monta el vídeo: cada escena se dibuja en un proceso y al final se unen con el audio."""

import logging
import os
import re
import subprocess
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

from bot.shorts import audio
from bot.shorts.ajustes import ALTO, ANCHO, CRF, DURACION_MAX, DURACION_MIN, FPS
from bot.shorts.ffmpeg import ejecutable, ejecutar

log = logging.getLogger(__name__)


def _dibujar(escena, ruta):
    """Un proceso por escena. Devuelve los fotogramas dibujados."""
    n = round(escena.duracion * FPS)
    escena.abrir()
    with tempfile.TemporaryFile() as errores:
        p = subprocess.Popen([ejecutable(), "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", f"{ANCHO}x{ALTO}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                              "-crf", str(CRF), "-pix_fmt", "yuv420p", "-threads", "2", ruta], stdin=subprocess.PIPE, stderr=errores)
        corte = None
        try:
            for i in range(n):
                fotograma = escena.fotograma(i / FPS).tobytes()
                try:
                    p.stdin.write(fotograma)
                except OSError as e:   # FFmpeg se ha cerrado: el motivo está en su salida de errores
                    corte = e
                    break
        finally:
            try:
                p.stdin.close()
            except OSError as e:
                corte = corte or e
            codigo = p.wait()
            escena.cerrar()
        if codigo != 0 or corte:
            errores.seek(0)
            detalle = errores.read().decode("utf-8", "replace").strip()[-300:]
            raise RuntimeError(f"FFmpeg terminó con código {codigo} en {os.path.basename(ruta)} ({corte or 'sin corte'}): {detalle}")
    return n


def montar(escenas, carpeta, ruta_final, estilo="listas"):
    """`estilo`: carpeta de assets/musica. Devuelve el crédito de la música."""
    t0 = time.time()
    for e in escenas:   # duración exacta en fotogramas: si no, el audio se va descuadrando
        e.duracion = round(e.duracion * FPS) / FPS
    frases = [f for e in escenas for _, f in e.voces]
    credito = audio.mezclar(escenas, audio.voces(frases, carpeta) if frases else {}, os.path.join(carpeta, "audio.wav"), estilo)
    partes = [os.path.join(carpeta, f"escena_{i}.mp4") for i in range(len(escenas))]
    with ProcessPoolExecutor(max_workers=max(2, min(6, os.cpu_count() or 2))) as ex:
        list(ex.map(_dibujar, escenas, partes))
    lista = os.path.join(carpeta, "partes.txt")
    with open(lista, "w", encoding="utf-8") as f:
        f.writelines(f"file '{os.path.basename(p)}'\n" for p in partes)
    ejecutar("-f", "concat", "-safe", 0, "-i", lista, "-i", os.path.join(carpeta, "audio.wav"), "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", ruta_final)
    log.info(f"Vídeo montado en {time.time() - t0:.0f} s")
    return credito


def comprobar(ruta):
    """Último control antes de publicar: duración, sonido y que no haya tramos en negro. Lanza RuntimeError si algo falla."""
    p = subprocess.run([ejecutable(), "-nostdin", "-hide_banner", "-i", ruta, "-vf", "scale=270:-1,blackdetect=d=0.4:pix_th=0.08",
                        "-af", "volumedetect", "-f", "null", "-"], capture_output=True, timeout=120)
    texto = p.stderr.decode("utf-8", "replace")
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", texto).groups()
    duracion = int(h) * 3600 + int(m) * 60 + float(s)
    volumen = re.search(r"mean_volume: (-?[\d.]+) dB", texto)
    if not DURACION_MIN <= duracion <= DURACION_MAX:
        raise RuntimeError(f"duración de {duracion:.1f} s")
    if not volumen or float(volumen.group(1)) < -32:
        raise RuntimeError("el vídeo no tiene sonido")
    if "black_start" in texto:
        raise RuntimeError("hay un tramo en negro")
    log.info(f"Control final: {duracion:.1f} s, volumen medio {volumen.group(1)} dB, sin tramos en negro")
    return duracion
