"""Bot de YouTube Shorts de videojuegos y cultura friki.

Uso:
    python main.py                       genera un Short y lo programa en la próxima hora libre
    python main.py --ya                  lo publica al momento
    python main.py --no-subir            genera el vídeo sin subirlo (no escribe en la base de datos)
    python main.py --formato emojis      fuerza el formato (ver bot/shorts/ajustes.py)
    python main.py --stats               actualiza y muestra las estadísticas"""

import argparse
import logging
import os
import shutil
import sys
import time
from datetime import datetime

from bot import db
from bot.calendario import proxima_hora_libre
from bot.config import BASE_DIR, DIR_VIDEOS, NOMBRE_CANAL, PROGRAMAR_PUBLICACION, YOUTUBE_API_KEY
from bot.historial import (
    aplicar_stats, cargar_stats, guardar_en_historial, guardar_stats, id_valido, leer_historial, siguiente_episodio,
)
from bot.planificacion import imprimir_resumen
from bot.shorts import render
from bot.shorts.ajustes import DIR_TRABAJO, FAMILIA, INTENTOS_FORMATO, MUSICA
from bot.shorts.formatos import CONSTRUCTORES, Contexto, SinMaterial
from bot.shorts.plan import elegir_formato, elegir_variantes, propios
from bot.youtube.cliente import actualizar_estadisticas, actualizar_retencion, crear_servicio_youtube
from bot.youtube.subida import subir_a_youtube

log = logging.getLogger("main")


def leer_argumentos():
    parser = argparse.ArgumentParser(description=f"Bot de Shorts {NOMBRE_CANAL}")
    parser.add_argument("-v", "--verbose", action="store_true", help="muestra también el detalle (tráileres, descartes...)")
    parser.add_argument("--ya", action="store_true", help="publica al momento en vez de programarlo")
    parser.add_argument("--no-subir", action="store_true", help="genera el vídeo pero no lo publica ni toca el historial")
    parser.add_argument("--formato", choices=sorted(CONSTRUCTORES), help="fuerza el formato del vídeo")
    parser.add_argument("--stats", action="store_true", help="actualiza y muestra las estadísticas del canal")
    return parser.parse_args()


def preparar_registro(detalle):
    for flujo in (sys.stdout, sys.stderr):  # que los acentos no rompan la consola de Windows
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    logging.basicConfig(level=logging.DEBUG if detalle else logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    for ruidoso in ("googleapiclient", "urllib3", "PIL", "asyncio", "aiohttp", "edge_tts", "charset_normalizer"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)


def crear_video(videos, publicar_en=None, forzado=None):
    """Genera, monta y comprueba un vídeo. Si un formato no tiene material, prueba con otro.
    Devuelve (guion, ruta, crédito de la música) o None."""
    descartados = set()
    for _ in range(INTENTOS_FORMATO):
        shutil.rmtree(DIR_TRABAJO, ignore_errors=True)
        os.makedirs(DIR_TRABAJO)
        variantes = elegir_variantes(propios(videos))
        ctx = Contexto(videos, os.path.abspath(DIR_TRABAJO), variantes["voz"] == "si", publicar_en)
        formato = forzado or elegir_formato(videos, ctx, descartados)
        log.info(f"Formato: {formato}")
        try:
            guion = CONSTRUCTORES[formato](ctx)
            guion.variantes = variantes
            guion.episodio = siguiente_episodio(videos, guion.tema)
            if formato != "gratis_epic":
                guion.titulo = f"{guion.titulo} #{guion.episodio}"
            log.info(f"Título: {guion.titulo}")
            for texto in guion.textos:
                log.info(f"  · {texto}")
            ruta = os.path.join(DIR_VIDEOS, f"{formato}_{datetime.now():%Y%m%d_%H%M%S}.mp4")
            credito = render.montar(guion.escenas, ctx.carpeta, ruta, MUSICA.get(FAMILIA.get(guion.formato, guion.formato), "listas"))
            render.comprobar(ruta)
            return guion, ruta, credito
        except SinMaterial as e:
            log.warning(f"Formato {formato} sin material ({e}): pruebo con otro.")
        except Exception:
            log.exception(f"Falló el formato {formato}: pruebo con otro.")
        if not forzado:
            descartados.add(formato)
    return None


def main():
    args = leer_argumentos()
    preparar_registro(args.verbose)
    os.chdir(BASE_DIR)
    os.makedirs(DIR_VIDEOS, exist_ok=True)
    inicio = time.time()
    log.info(f"Bot de Shorts {NOMBRE_CANAL}")

    if args.no_subir:
        db.SOLO_LECTURA = True
    try:
        videos, stats = leer_historial(), cargar_stats()
    except Exception as e:
        if not args.no_subir:
            raise
        log.warning(f"Sin base de datos ({str(e)[:100]}): la prueba sigue sin historial.")
        videos, stats = [], {}
    aplicar_stats(videos, stats)
    log.info(f"Historial: {len(videos)} vídeos ({sum(1 for v in videos if id_valido(v.get('video_id')))} con enlace de YouTube)")

    if args.no_subir:
        resultado = crear_video(videos, forzado=args.formato)
        if resultado:
            log.info(f"Modo prueba: vídeo en {resultado[1]} (no se publica). Tiempo total: {time.time() - inicio:.0f} s")
        return 0 if resultado else 1

    publicar_en = None
    if PROGRAMAR_PUBLICACION and not args.ya and not args.stats:
        publicar_en = proxima_hora_libre(videos)
        if publicar_en is None:
            log.info("Las próximas horas de publicación ya tienen vídeo programado. Usa --ya para publicar igualmente.")
            return 0
        log.info(f"Se programará para el {publicar_en:%Y-%m-%d a las %H:%M} UTC")
    youtube = crear_servicio_youtube(permitir_navegador=True)
    if youtube is None and not args.stats:
        log.error("Sin acceso a YouTube: se cancela antes de montar nada.")
        return 1
    if youtube is not None or YOUTUBE_API_KEY:
        cambio = actualizar_estadisticas(videos, stats, youtube)
        cambio = actualizar_retencion(videos, stats) or cambio
        if cambio:
            guardar_stats(stats)
            aplicar_stats(videos, stats)
    imprimir_resumen(videos, detallado=args.stats)
    if args.stats:
        return 0

    resultado = crear_video(videos, publicar_en, args.formato)
    if not resultado:
        log.error("Ningún formato ha salido bien: no se publica nada.")
        return 1
    guion, ruta, credito = resultado
    publicado, video_id = subir_a_youtube(youtube, ruta, guion, credito, publicar_en)
    if not publicado:
        return 1
    guardar_en_historial(guion, video_id, publica=publicar_en)
    log.info(f"Historial actualizado. Tiempo total: {time.time() - inicio:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
