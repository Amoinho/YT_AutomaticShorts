# -*- coding: utf-8 -*-
"""Consultas sobre el catálogo: alias, nombre en español, universo, temática y núcleo del nombre de un personaje."""

from functools import lru_cache

from bot.catalogo.formatos import FORMATO_NICHO, FORMATOS
from bot.catalogo.juegos import EXTRA_ALIAS, FORMATOS_JUEGOS, JUEGOS
from bot.catalogo.personajes import NICHO, PERSONAJES
from bot.utils import limpiar_texto, normalizar_texto


@lru_cache(maxsize=1)
def _mapa_alias():
    mapa = {}
    for canon, es in [(c, info[2]) for c, info in PERSONAJES.items()] + [(c, info[2]) for c, info in JUEGOS.items()]:
        for nombre in (canon, es):
            if nombre:
                n = normalizar_texto(nombre)
                mapa[n] = canon
                mapa[n.replace(" ", "")] = canon
    for alias, canon in EXTRA_ALIAS.items():
        mapa[alias] = canon
        mapa[alias.replace(" ", "")] = canon
    return mapa


def clave_personaje(nombre):
    """Nombre canónico (el de PERSONAJES) a partir de cualquier variante: 'Capitán América' -> 'Captain America'."""
    n = normalizar_texto(nombre)
    if not n:
        return ""
    mapa = _mapa_alias()
    return mapa.get(n) or mapa.get(n.replace(" ", "")) or limpiar_texto(nombre)


def nombre_es(personaje):
    info = PERSONAJES.get(personaje) or JUEGOS.get(personaje)
    return (info[2] or personaje) if info else personaje


def universo_de(personaje):
    """Marvel / DC para cómics; la franquicia (p. ej. 'God of War') para videojuegos."""
    if personaje in PERSONAJES:
        return PERSONAJES[personaje][0]
    if personaje in JUEGOS:
        return JUEGOS[personaje][0]
    return NICHO.get(personaje)


def tematica_de(tema):
    return "videojuegos" if tema in JUEGOS else "comics"


def info_formato(clave):
    if clave == "nicho":
        return FORMATO_NICHO
    return FORMATOS.get(clave) or FORMATOS_JUEGOS.get(clave) or FORMATOS["curiosidades"]


def nombre_para_prompt(personaje):
    es = nombre_es(personaje)
    return es if es == personaje else f"{es} ({personaje})"


def es_personaje_ambiguo(personaje):
    ambiguos = {
        "black adam", "flash", "the flash", "cyborg", "joker", "venom",
        "the thing", "punisher", "daredevil", "kingpin",
        "bane", "penguin", "riddler", "electro", "sandman", "lizard",
        "vulture", "black widow", "vision", "falcon", "storm", "cyclops",
        "cable", "domino", "apocalypse", "magneto", "juggernaut", "mystique",
        "beast", "rogue", "gambit", "nightcrawler", "colossus", "kitty pryde",
        "shazam", "catwoman", "two face", "poison ivy", "mr freeze", "lobo",
        "blade", "sentry", "robin", "raven", "knull", "gor", "hela", "drax", "clayface",
        "maestro", "spawn", "invincible", "iceman", "black cat", "abomination", "elektra", "electro",
    }
    return normalizar_texto(personaje) in ambiguos


PALABRAS_GENERICAS = {"the", "el", "la", "los", "de", "del", "al", "que", "doctor", "captain", "capitan",
                      "capitana", "mister", "mr", "professor", "profesor", "man", "who"}
# Palabras que por sí solas no identifican al personaje ("green", "cazador"...): exigen el nombre completo
PALABRAS_DEBILES = {"green", "red", "black", "blue", "silver", "white", "dark", "two", "dos", "scarlet", "ghost",
                    "human", "moon", "winter", "iron", "star", "ant", "she", "marvel", "cosa", "soldado", "beast",
                    "boy", "poison", "reverse", "laughs", "rie", "hunter", "cazador", "conqueror", "conquistador"}


def nucleo_nombre(nombre):
    """Palabra que identifica al personaje: 'Doctor Doom' -> 'doom', 'Kraven el Cazador' -> 'kraven'."""
    return next((w for w in normalizar_texto(nombre).split()
                 if len(w) >= 3 and w not in PALABRAS_GENERICAS | PALABRAS_DEBILES), None)
