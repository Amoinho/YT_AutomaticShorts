# -*- coding: utf-8 -*-
"""BRUCEPINGÜIN · Bot de YouTube Shorts automáticos sobre cómics (Marvel, DC y más) y videojuegos.

Punto de entrada. Orquesta el flujo completo:
    historial + visitas reales + tendencias de Wikipedia -> tema y formato -> datos reales (Wikipedia)
    -> guion (Groq) -> verificación -> voz, imágenes y montaje -> subida a YouTube programada (bot/calendario.py).

Uso:
    python main.py                  Genera un Short y lo programa en la siguiente hora de publicación libre
    python main.py --ya             Lo publica al momento (sin programar)
    python main.py --no-subir       Genera el vídeo sin publicarlo (no toca el historial)
    python main.py --solo-guion     Solo genera el guion (cache/ultimo_guion.json)
    python main.py --guion F.json   Monta un guion ya generado (0 tokens)
    python main.py --stats          Actualiza y muestra qué temas, formatos, variantes y tendencias funcionan
    python main.py --tematica videojuegos           Fuerza la temática (comics o videojuegos) de este vídeo
    python main.py --tema "Batman" --formato versus Fuerza el tema y/o el formato (para pruebas)"""

import logging
import argparse
import asyncio
import json
import os
import sys
import time

from bot.calendario import proxima_hora_libre
from bot.catalogo.consultas import clave_personaje
from bot.catalogo.formatos import FORMATOS
from bot.catalogo.juegos import FORMATOS_JUEGOS
from bot.catalogo.personajes import PERSONAJES
from bot.config import (
    BASE_DIR, DIR_CACHE, DIR_MUSICA, DIR_SFX, DIR_VIDEOS, INTENTOS_TEMA, NOMBRE_CANAL, PROGRAMAR_PUBLICACION,
    RUTA_ULTIMO_GUION, YOUTUBE_API_KEY,
)
from bot.guion.generador import generar_guion
from bot.guion.normalizacion import normalizar_guion
from bot.historial import (
    aplicar_stats, asignar_serie, cargar_stats, guardar_en_historial, guardar_stats, id_valido, leer_historial,
)
from bot.investigacion.demanda import actualizar_demanda, imprimir_tendencias
from bot.investigacion.wikipedia import obtener_contexto
from bot.planificacion import imprimir_resumen, planificar_video
from bot.utils import limpiar_texto, sin_asteriscos
from bot.video.montaje import montar_video
from bot.youtube.cliente import actualizar_estadisticas, actualizar_retencion, crear_servicio_youtube
from bot.youtube.subida import subir_a_youtube

log = logging.getLogger("main")


def leer_argumentos():
    parser = argparse.ArgumentParser(description=f"Bot de Shorts {NOMBRE_CANAL}")
    parser.add_argument("-v", "--verbose", action="store_true", help="muestra también el detalle (imágenes, cortes...)")
    parser.add_argument("--ya",action="store_true", help="publica al momento en vez de programarlo")
    parser.add_argument("--no-subir", action="store_true", help="genera el vídeo pero no lo publica ni toca el historial")
    parser.add_argument("--solo-guion", action="store_true", help="solo genera el guion (cache/ultimo_guion.json)")
    parser.add_argument("--guion", help="monta un guion JSON ya generado (no gasta tokens)")
    parser.add_argument("--stats", action="store_true", help="actualiza y muestra las estadísticas del canal")
    parser.add_argument("--tematica", choices=["comics", "videojuegos"], help="fuerza la temática de este vídeo")
    parser.add_argument("--tema", help='fuerza el tema: un personaje o un juego del catálogo (p. ej. "Batman")')
    parser.add_argument("--formato", choices=sorted({*FORMATOS, *FORMATOS_JUEGOS, "nicho"}),
                        help="fuerza el formato del vídeo (para pruebas)")
    return parser.parse_args()


def cargar_guion_local(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        crudo = json.load(f)
    plan = crudo.pop("_plan", None) or {"personaje": clave_personaje(crudo.get("personaje")), "formato": "curiosidades"}
    plan.setdefault("rival", None)
    plan.setdefault("secuela_de", None)
    plan.setdefault("parte", None)
    if plan.get("personaje") not in PERSONAJES:
        plan["personaje"] = limpiar_texto(crudo.get("personaje")) or plan.get("personaje")
    return normalizar_guion(crudo, plan), plan


async def main():
    for flujo in (sys.stdout, sys.stderr):  # que los acentos no rompan la consola de Windows
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = leer_argumentos()
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, stream=sys.stdout,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    for ruidoso in ("httpx", "googleapiclient", "urllib3", "primp", "ddgs"):  # librerías con logs internos
        logging.getLogger(ruidoso).setLevel(logging.WARNING)
    ruta_guion = os.path.abspath(args.guion) if args.guion else None
    os.chdir(BASE_DIR)
    for carpeta in ("historial", DIR_CACHE, DIR_VIDEOS, DIR_MUSICA, DIR_SFX):
        os.makedirs(carpeta, exist_ok=True)
    inicio = time.time()

    log.info(f"Bot de Shorts {NOMBRE_CANAL}")

    videos = leer_historial()
    stats = cargar_stats()
    aplicar_stats(videos, stats)
    log.info(f"Historial: {len(videos)} vídeos ({sum(1 for v in videos if id_valido(v.get('video_id')))} con enlace de YouTube)")

    publicar = not (args.no_subir or args.solo_guion)
    # Hora a la que saldrá el vídeo: la primera hora de publicación libre (antes de gastar tokens ni render)
    publicar_en = None
    if publicar and PROGRAMAR_PUBLICACION and not args.ya:
        publicar_en = proxima_hora_libre(videos)
        if publicar_en is None:
            log.info("Las próximas horas de publicación ya tienen vídeo programado. Usa --ya para publicar igualmente.")
            return 0
        log.info(f"Se programará para el {publicar_en:%Y-%m-%d a las %H:%M} UTC")
    youtube = None
    if publicar or args.stats:
        youtube = crear_servicio_youtube(permitir_navegador=True)
        if publicar and youtube is None:
            log.error("Sin acceso a YouTube: se cancela antes de gastar tokens y minutos de render.")
            return 1
    if youtube is not None or (args.stats and YOUTUBE_API_KEY):
        cambio = actualizar_estadisticas(videos, stats, youtube)
        cambio = actualizar_retencion(videos, stats) or cambio
        if cambio:
            guardar_stats(stats)
            aplicar_stats(videos, stats)
    imprimir_resumen(videos, detallado=args.stats)

    # Demanda y tendencias de Wikipedia: qué busca la gente hoy (se mide como mucho una vez al día).
    # En producción se guarda en historial/ (lo sube el workflow); en las pruebas, en cache/.
    demanda = None
    if args.stats or not ruta_guion:
        demanda = actualizar_demanda(en_repo=publicar)
        imprimir_tendencias(demanda)
    if args.stats:
        return 0

    if ruta_guion:
        datos, plan = cargar_guion_local(ruta_guion)
        if not datos:
            log.error(f"El guion {ruta_guion} no es válido.")
            return 1
    else:
        # Si un tema no sale sin inventar datos se prueba otro, ya en formato de curiosidades: la introducción
        # del artículo siempre lo cubre, y los formatos concretos (debilidad, what if...) a menudo no.
        for intento_tema in range(INTENTOS_TEMA):
            plan = planificar_video(videos, args.tematica, demanda, forzar_tema=args.tema, forzar_formato=args.formato)
            if intento_tema > 0 and plan.get("formato") != "nicho" and not args.formato:
                plan.update(formato="vj_curiosidades" if plan.get("tematica") == "videojuegos" else "curiosidades",
                            rival=None, secuela_de=None, parte=None)
            contexto, plan["wiki"] = obtener_contexto(plan, videos)
            datos = await generar_guion(plan, videos, contexto)
            if datos:
                break
            if intento_tema < INTENTOS_TEMA - 1:
                log.info("Pruebo con otro tema, en formato de curiosidades (Wikipedia siempre lo cubre).")
                await asyncio.sleep(30)  # que se recupere el límite de tokens por minuto de Groq
        if not datos:
            log.error("No se pudo generar un guion válido.")
            return 1

    datos = asignar_serie(datos, plan, videos)
    with open(RUTA_ULTIMO_GUION, "w", encoding="utf-8") as f:
        json.dump({**datos, "_plan": plan}, f, ensure_ascii=False, indent=2)

    log.info("Guion listo")
    log.info(f"Personaje: {datos['personaje']} · Formato: {plan.get('formato')}")
    log.info(f"Título: {datos['titulo_youtube']}")
    log.info(f"Rótulo: {datos['titulo_pantalla']}")
    for n, e in enumerate(datos["escenas"], start=1):
        log.info(f"  {n}. {sin_asteriscos(e['texto'])}")
    if args.solo_guion:
        log.info(f"Guion guardado en {RUTA_ULTIMO_GUION}. Móntalo con: python main.py --guion {RUTA_ULTIMO_GUION} --no-subir")
        return 0

    ruta_final, credito = await montar_video(datos)

    if not publicar:
        log.info(f"Modo prueba: vídeo en {ruta_final} (no se publica ni se guarda en el historial).")
        return 0

    publicado, video_id = subir_a_youtube(youtube, ruta_final, datos, plan, credito, publicar_en)
    if not publicado:
        return 1
    guardar_en_historial(datos, plan, video_id, publica=publicar_en)
    log.info(f"Historial actualizado. Tiempo total: {time.time() - inicio:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
