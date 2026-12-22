"""Elige el formato de cada vídeo: al principio por sus pesos y, con datos, según las visitas y el enganche reales."""

import logging

from bot.config import rng
from bot.planificacion import eleccion_ponderada, multiplicadores
from bot.shorts.ajustes import FAMILIA, FORMATOS, PROB_EXPLORACION, VARIANTES, VERSION
from bot.shorts.formatos import regalo_pendiente

log = logging.getLogger(__name__)


def propios(videos):
    """Solo los vídeos de este sistema: los antiguos no dicen nada de estos formatos."""
    return [v for v in videos if v.get("montaje") == VERSION]


def elegir_variantes(videos, explorar=False):
    elegidas = {}
    for grupo, opciones in VARIANTES.items():
        mult = {} if explorar else multiplicadores(videos, f"var_{grupo}")
        elegidas[grupo] = eleccion_ponderada({o: w * mult.get(o, 1.0) for o, w in opciones.items()})
    return elegidas


def elegir_formato(videos, ctx, descartados=()):
    """Un juego de pago gratis va siempre primero: caduca y es lo que más se comparte. El resto se sortea."""
    if "gratis_epic" not in descartados and regalo_pendiente(ctx):
        return "gratis_epic"
    videos = propios(videos)
    explorar = rng.random() < PROB_EXPLORACION
    mult = {} if explorar else multiplicadores(videos, "formato")
    ultimas = [FAMILIA.get(v.get("formato"), v.get("formato")) for v in videos[-2:]]
    recientes = [v.get("formato") for v in videos[-4:]]
    pesos = {}
    for formato, peso in FORMATOS.items():
        if formato in descartados:
            continue
        familia = FAMILIA.get(formato, formato)
        if ultimas and familia == ultimas[-1]:
            peso *= 0.1    # dos seguidos iguales hacen que el canal parezca automático
        elif familia in ultimas:
            peso *= 0.6
        if formato in recientes:
            peso *= 0.5
        pesos[formato] = peso * mult.get(formato, 1.0)
    return eleccion_ponderada(pesos)
