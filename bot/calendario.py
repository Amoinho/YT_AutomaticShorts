"""Decide si hace falta un vídeo: busca la próxima hora de publicación libre.

Los cron de GitHub llegan con horas de retraso o no llegan, así que el workflow se lanza cada 3 h y aquí se
mira si queda alguna hora de las próximas 24 h sin vídeo. Escribe toca=true/false en $GITHUB_OUTPUT.

Uso: python -m bot.calendario [--forzar]
"""

import logging
import os
import sys
from datetime import datetime, timedelta, timezone

from bot.config import HORAS_PUBLICACION_UTC, HORIZONTE_PUBLICACION_H, MARGEN_PUBLICACION_MIN
from bot.historial import leer_historial

log = logging.getLogger(__name__)

TOLERANCIA_HUECO_MIN = 60  # un vídeo programado a menos de 1 h de una hora de publicación la ocupa


def horas_publicacion(desde, hasta):
    """Horas de publicación (UTC) entre desde y hasta, ordenadas."""
    horas = []
    dia = desde.date() - timedelta(days=1)
    while dia <= hasta.date():
        for hhmm in HORAS_PUBLICACION_UTC:
            h, m = (int(x) for x in hhmm.split(":"))
            t = datetime(dia.year, dia.month, dia.day, h, m, tzinfo=timezone.utc)
            if desde <= t <= hasta:
                horas.append(t)
        dia += timedelta(days=1)
    return sorted(horas)


def horas_ocupadas(videos):
    """Horas de publicación (UTC) que ya tienen un vídeo programado."""
    ocupadas = []
    for v in videos:
        try:
            ocupadas.append(datetime.strptime(v["publica"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc))
        except (KeyError, TypeError, ValueError):
            pass
    return ocupadas


def proxima_hora_libre(videos, ahora=None):
    """Primera hora de publicación libre del horizonte, o None si todas tienen ya su vídeo."""
    ahora = ahora or datetime.now(timezone.utc)
    ocupadas = horas_ocupadas(videos)
    candidatas = horas_publicacion(ahora + timedelta(minutes=MARGEN_PUBLICACION_MIN),
                                   ahora + timedelta(hours=HORIZONTE_PUBLICACION_H))
    for t in candidatas:
        if all(abs((t - o).total_seconds()) >= TOLERANCIA_HUECO_MIN * 60 for o in ocupadas):
            return t
    return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stdout)
    forzar = "--forzar" in sys.argv
    hora = proxima_hora_libre(leer_historial())
    toca = forzar or hora is not None
    if forzar:
        log.info("Ejecución manual forzada: se genera un vídeo.")
    elif hora:
        log.info(f"Hueco libre a las {hora:%Y-%m-%d %H:%M} UTC: se genera un vídeo para esa hora.")
    else:
        log.info(f"Las horas de publicación de las próximas {HORIZONTE_PUBLICACION_H} h ya tienen vídeo. Nada que hacer.")
    salida = os.getenv("GITHUB_OUTPUT")
    if salida:
        with open(salida, "a", encoding="utf-8") as f:
            f.write(f"toca={'true' if toca else 'false'}\n")


if __name__ == "__main__":
    main()
