# -*- coding: utf-8 -*-
"""Limpieza y normalización del guion que devuelve la IA (título, resaltados, opciones, bucle final)."""

import logging
import re

from bot.catalogo.consultas import nombre_es, nucleo_nombre, tematica_de, universo_de
from bot.config import BUCLE, MAX_IMAGENES_ESCENA, MIN_ESCENAS, PUENTES_BUCLE, rng, TOTAL_ESCENAS
from bot.utils import limpiar_texto, normalizar_texto, recortar, sin_asteriscos

log = logging.getLogger(__name__)


def asegurar_nombre_en_titulo(titulo, personaje):
    """El nombre del personaje en el título es lo que te hace aparecer en las búsquedas."""
    palabras = normalizar_texto(titulo).split()
    t = f" {' '.join(palabras)} "
    for nombre in {personaje, nombre_es(personaje)}:
        n = normalizar_texto(nombre)
        if not n:
            continue
        if f" {n} " in t or f" {n.replace(' ', '')} " in t:
            return titulo
        nucleo = nucleo_nombre(nombre)
        if nucleo and nucleo in palabras:
            return titulo
    return f"{nombre_es(personaje)}: {titulo}"[:100]


def limitar_resaltados(texto, maximo=2):
    """Máximo 2 palabras en amarillo por escena (si todo se resalta, nada destaca)."""
    contador = 0

    def sustituir(m):
        nonlocal contador
        palabra = m.group(1).strip()
        if " " in palabra or not palabra:   # frases enteras marcadas: sin resaltar
            return m.group(1)
        contador += 1
        return f"*{palabra}*" if contador <= maximo else palabra

    return re.sub(r"\*([^*\n]+?)\*", sustituir, texto)


def opciones_de_pregunta(texto):
    """Las dos opciones de la pregunta final («¿Batman o Wolverine?», «¿Lo perdonarías: sí o no?») para la encuesta."""
    for pregunta in reversed(re.findall(r"¿([^¿?]+)\?", sin_asteriscos(texto))):
        m = re.search(r"(?:^|[:,;]\s*)([^:,;]+?)\s+[ou]\s+([^:,;]+)$", pregunta.strip())
        if m and all(1 <= len(x.split()) <= 3 for x in m.groups()):
            return [m.group(1).strip(), m.group(2).strip()]
    return []


def normalizar_guion(datos, plan):
    """Valida y arregla el JSON en local (evita repetir llamadas a la IA por fallos menores)."""
    if not isinstance(datos, dict):
        return None
    escenas = datos.get("escenas")
    n = plan.get("n_escenas") or TOTAL_ESCENAS
    if not isinstance(escenas, list) or len(escenas) < MIN_ESCENAS:
        return None
    if len(escenas) > n + 1:  # sobran: se conserva la última, que es la que lleva la pregunta final
        escenas = escenas[:n] + escenas[-1:]
    personaje = plan.get("personaje") or limpiar_texto(datos.get("personaje"))
    if not personaje:
        return None

    limpias = []
    for e in escenas:
        if not isinstance(e, dict):
            return None
        texto = re.sub(r"\s*\([^)]*\)", "", limpiar_texto(e.get("texto")))  # los paréntesis se leen mal en voz alta
        texto = limitar_resaltados(texto)
        if len(texto.split()) < 3:
            return None
        consultas = list(dict.fromkeys(sin_asteriscos(q) for q in (e.get("imagenes") or []) if sin_asteriscos(q)))
        if not consultas:
            consultas = [f"{personaje} comic art"]
        if len(consultas) < 2:
            consultas.append(f"{consultas[0]} comic panel")
        limpias.append({"texto": texto, "cita": limpiar_texto(e.get("cita")),
                        "imagenes": consultas[:MAX_IMAGENES_ESCENA]})

    # Ganchos candidatos: la escena 1 y sus formulaciones alternativas (el verificador elige el mejor)
    ganchos = [limpias[0]["texto"]]
    for g in list(datos.get("ganchos_alternativos") or []) + list((datos.get("ganchos") or [])[1:]):
        g = limitar_resaltados(re.sub(r"\s*\([^)]*\)", "", limpiar_texto(g)))
        if 5 <= len(g.split()) <= 18 and normalizar_texto(g) not in {normalizar_texto(x) for x in ganchos}:
            ganchos.append(g)
    opciones = [recortar(sin_asteriscos(o).strip(" ¿?¡!."), 24) for o in (datos.get("opciones") or [])
                if isinstance(o, str) and sin_asteriscos(o).strip(" ¿?¡!.")]
    if len(opciones) != 2 or any(len(o.split()) > 4 for o in opciones):
        opciones = opciones_de_pregunta(limpias[-1]["texto"])

    universo = universo_de(personaje) or "Marvel"
    titulo = sin_asteriscos(datos.get("titulo_youtube")).replace("<", "").replace(">", "")
    titulo = asegurar_nombre_en_titulo(titulo or f"Lo que nadie te contó de {nombre_es(personaje)}", personaje)
    if plan.get("parte") and f"(parte {plan['parte']})" not in titulo.lower():
        titulo = f"{titulo[:88].rstrip()} (Parte {plan['parte']})"
    rotulo = limpiar_texto(datos.get("titulo_pantalla")) or " ".join(sin_asteriscos(limpias[0]["texto"]).split()[:6])

    palabras = sum(len(e["texto"].split()) for e in limpias)
    if palabras > 135:
        log.warning(f"Guion largo ({palabras} palabras): el vídeo durará más de ~45 s.")

    return {
        "personaje": personaje,
        "universo": universo,
        "tematica": plan.get("tematica") or tematica_de(personaje),
        "formato": plan.get("formato"),
        "rival": plan.get("rival"),
        "variantes": dict(plan.get("variantes") or {}),
        "titulo_youtube": titulo[:100],
        "titulo_pantalla": recortar(rotulo, 70),
        "descripcion_youtube": sin_asteriscos(datos.get("descripcion_youtube")).replace("<", "").replace(">", "")[:900],
        "fuente": recortar(sin_asteriscos(datos.get("fuente")), 120),
        "resumen": recortar(sin_asteriscos(datos.get("resumen")), 220),
        "ganchos": ganchos[:4],
        "opciones": opciones,
        "escenas": limpias,
    }


def rematar_guion(datos, plan):
    """Últimos retoques cuando el guion ya está comprobado: la coletilla del bucle y la encuesta del final."""
    escenas = datos["escenas"]
    gancho = escenas[0]["texto"].lstrip("*¡ ")
    final = escenas[-1]["texto"].rstrip()
    con_bucle = BUCLE and (plan.get("variantes") or {}).get("bucle", "si") == "si"
    ya_tiene = any(final.endswith(x) for x in PUENTES_BUCLE)
    if con_bucle and not ya_tiene and not gancho.startswith("¿"):  # "Y es que ¿y si...?" no suena bien
        escenas[-1]["texto"] = f"{final} {rng.choice(PUENTES_BUCLE)}"
    if len(datos.get("opciones") or []) != 2:
        datos["opciones"] = opciones_de_pregunta(final)
    return datos
