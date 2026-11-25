# -*- coding: utf-8 -*-
"""Demanda y tendencias: qué busca la gente hoy según las visitas de Wikipedia.

Todo con la API pública de Wikipedia (gratis, sin clave). Se calcula una vez al día y se guarda en
historial/demanda.json (o en cache/ en las pruebas en local)."""

import logging
import json
import os
import re
import statistics
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import requests

from bot.catalogo.consultas import _mapa_alias, universo_de
from bot.catalogo.juegos import JUEGOS
from bot.catalogo.personajes import PERSONAJES
from bot.config import (
    DEMANDA, DESCUBRIR_JUEGOS, DIAS_JUEGO_DESCUBIERTO, HORAS_DEMANDA, MIN_VISITAS_TENDENCIA, PESO_EN_DEMANDA,
    RUTA_DEMANDA, RUTA_DEMANDA_LOCAL, UMBRAL_TENDENCIA,
)
from bot.investigacion.wikipedia import _es_pagina_de_comic, _wiki, WIKI_API, WIKI_API_ES, WIKI_HEADERS, WIKI_TITULOS
from bot.utils import normalizar_texto

log = logging.getLogger(__name__)


def temas_de_moda(demanda):
    """Temas del catálogo cuyas visitas se han disparado estos días: {tema: ratio}."""
    return {t: d["ratio"] for t, d in ((demanda or {}).get("temas") or {}).items()
            if (t in PERSONAJES or t in JUEGOS) and (d.get("ratio") or 0) >= UMBRAL_TENDENCIA
            and (d.get("reciente") or 0) >= MIN_VISITAS_TENDENCIA}


NS_WIKI = ("Wikipedia:", "Especial:", "Archivo:", "Anexo:", "Categoría:", "Portal:", "Ayuda:", "Plantilla:",
           "Usuario:", "Wikiproyecto:", "Special:", "File:")


def _cargar_json(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _guardar_json(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, ruta)


def _wiki_paginas(titulos, props, api=None, hasta=None, **extra):
    """Varias páginas por petición (lotes de 50 títulos, siguiendo los 'continue' de la API).
    Devuelve {título pedido: página}; el título final tras las redirecciones queda en página["title"].
    'hasta' = time.time() límite: si se pasa, lanza TimeoutError (que no se coma los minutos del workflow)."""
    resultado = {}
    titulos = list(dict.fromkeys(t for t in titulos if t))
    for i in range(0, len(titulos), 50):
        lote = titulos[i:i + 50]
        params = {"action": "query", "titles": "|".join(lote), "redirects": 1, "prop": props, **extra}
        paginas, saltos = {}, {}
        for _ in range(20):
            if hasta and time.time() > hasta:
                raise TimeoutError("Wikipedia tarda demasiado")
            consulta = _wiki(params, api=api or WIKI_API)
            q = consulta.get("query", {})
            for x in q.get("normalized", []) + q.get("redirects", []):
                saltos[x["from"]] = x["to"]
            for p in q.get("pages", []):
                actual = paginas.setdefault(p["title"], {})
                for k, v in p.items():
                    if k == "pageviews" and isinstance(v, dict):
                        actual.setdefault("pageviews", {}).update(v)
                    elif k == "langlinks" and isinstance(v, list):
                        actual["langlinks"] = actual.get("langlinks", []) + v
                    else:
                        actual[k] = v
            if "continue" not in consulta:
                break
            params = {**params, **consulta["continue"]}
            time.sleep(0.35)
        for t in lote:
            final = t
            for _ in range(4):
                final = saltos.get(final, final)
            if final in paginas:
                resultado[t] = paginas[final]
        time.sleep(0.4)
    return resultado


def _visitas(pagina, minimo=20):
    """(mediana diaria de las semanas anteriores, media de los últimos 4 días) de una página, o None."""
    pv = (pagina or {}).get("pageviews") or {}
    valores = [pv[d] for d in sorted(pv)]
    while valores and valores[-1] is None:  # los días aún sin calcular llegan vacíos
        valores.pop()
    valores = [x or 0 for x in valores]
    if len(valores) < minimo:
        return None
    return float(statistics.median(valores[:-7])), float(statistics.mean(valores[-4:]))


def _candidatos_wiki(personaje):
    universo = universo_de(personaje)
    return [c for c in (WIKI_TITULOS.get(personaje), f"{personaje} (character)",
                        f"{personaje} ({universo} Comics)" if universo else None, f"{personaje} (comics)", personaje) if c]


def _aplicar_descubiertos(demanda):
    """Mete en el catálogo (solo en memoria) los videojuegos descubiertos en lo más visto de Wikipedia."""
    cambio = False
    for nombre, d in ((demanda or {}).get("descubiertos") or {}).items():
        if nombre not in JUEGOS and nombre not in PERSONAJES and d.get("en"):
            # sin historia "oscura" comprobada: solo formatos de datos, secretos, desarrollo y polémicas
            JUEGOS[nombre] = (nombre, "A", None, d["en"], False)
            cambio = True
    if cambio:
        _mapa_alias.cache_clear()


def _descubrir_juegos(demanda, hasta):
    """Videojuegos entre los artículos más vistos de es.wikipedia (ayer y anteayer) que no están en el catálogo:
    lanzamientos y juegos de los que todo el mundo habla. Se quedan DIAS_JUEGO_DESCUBIERTO días."""
    vistas, dias = defaultdict(int), 0
    for atras in range(1, 6):
        dia = datetime.now(timezone.utc) - timedelta(days=atras)
        r = requests.get("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/es.wikipedia/all-access/"
                         f"{dia:%Y/%m/%d}", headers=WIKI_HEADERS, timeout=15)
        if r.status_code != 200:
            continue
        dias += 1
        for a in r.json()["items"][0]["articles"]:
            if not a["article"].startswith(NS_WIKI):
                vistas[a["article"].replace("_", " ")] += a["views"]
        if dias == 2:
            break
    if not dias:
        return
    top = sorted(vistas, key=lambda t: -vistas[t])[:300]
    paginas = _wiki_paginas(top, "description|langlinks", api=WIKI_API_ES, hasta=hasta, lllang="en", lllimit="max")
    en_catalogo = {normalizar_texto(info[3]) for info in JUEGOS.values()} | {normalizar_texto(k) for k in JUEGOS}
    descubiertos = demanda.setdefault("descubiertos", {})
    ahora = time.time()
    for titulo_es, p in paginas.items():
        descripcion = (p.get("description") or "").lower()
        enlaces = p.get("langlinks") or []
        if not descripcion.startswith("videojuego") or not enlaces:
            continue  # "videojuego de 2026": fuera consolas, empresas, películas y series
        en = enlaces[0]["title"]
        nombre = re.sub(r"\s*\([^)]*\)\s*$", "", en).strip()
        if normalizar_texto(en) in en_catalogo or normalizar_texto(nombre) in en_catalogo or nombre in PERSONAJES:
            continue
        descubiertos[nombre] = {"en": en, "es": p.get("title") or titulo_es, "visto": ahora,
                                "vistas": round(vistas.get(titulo_es, 0) / dias)}
    for nombre in [n for n, d in descubiertos.items() if ahora - d.get("visto", 0) > DIAS_JUEGO_DESCUBIERTO * 86400]:
        del descubiertos[nombre]
    for nombre in sorted(descubiertos, key=lambda n: -descubiertos[n].get("vistas", 0))[12:]:
        del descubiertos[nombre]  # como mucho 12 a la vez
    if descubiertos:
        log.info("Juegos descubiertos en lo más visto: " + ", ".join(sorted(descubiertos)))
    _aplicar_descubiertos(demanda)


def actualizar_demanda(en_repo=False, forzar=False):
    """Visitas de Wikipedia de cada tema del catálogo -> demanda y tendencia. Una vez al día (HORAS_DEMANDA).
    · A diario: visitas de en.wikipedia de todo el catálogo (8 peticiones) -> tendencia de cada tema.
    · Por tandas (1/5 del catálogo cada día): visitas de es.wikipedia, que es el público del canal pero cuesta 8
      peticiones por cada 50 artículos. La popularidad cambia despacio; la tendencia sale del inglés, que es diaria.
    en_repo: se guarda en historial/ (lo sube el workflow); en las pruebas, en cache/ para no tocar el repositorio.
    Si Wikipedia falla, se sigue con lo último guardado (o con los tiers S/A/B si no hay nada)."""
    if not DEMANDA:
        return {}
    demanda = max((_cargar_json(r) for r in (RUTA_DEMANDA, RUTA_DEMANDA_LOCAL)), key=lambda d: d.get("ts", 0))
    _aplicar_descubiertos(demanda)
    if not forzar and time.time() - demanda.get("ts", 0) < HORAS_DEMANDA * 3600:
        return demanda
    log.info("Midiendo demanda y tendencias (visitas de Wikipedia)...")
    t0 = time.time()
    hasta = t0 + 170
    try:
        if DESCUBRIR_JUEGOS:
            try:
                _descubrir_juegos(demanda, hasta)
            except Exception as e:
                log.warning(f"No se pudieron buscar juegos nuevos: {str(e)[:100]}")
        # 1) artículo en inglés de cada personaje de cómic (se resuelve una vez y se guarda; 40 por pasada)
        articulos = demanda.setdefault("articulos", {})
        pendientes = [p for p in PERSONAJES if not articulos.get(p)][:40]
        if pendientes:
            paginas = _wiki_paginas([c for p in pendientes for c in _candidatos_wiki(p)], "description|pageprops",
                                    hasta=hasta)
            for p in pendientes:
                for c in _candidatos_wiki(p):
                    pagina = paginas.get(c)
                    a_mano = c == WIKI_TITULOS.get(p) and pagina and not pagina.get("missing")
                    if a_mano or _es_pagina_de_comic(pagina):
                        articulos[p] = pagina["title"]
                        break
        en_de = {tema: info[3] for tema, info in JUEGOS.items()}
        en_de.update({p: articulos[p] for p in PERSONAJES if articulos.get(p)})
        # 2) visitas en en.wikipedia (tendencia) + título del artículo en español
        en = _wiki_paginas(list(en_de.values()), "pageviews|langlinks", hasta=hasta,
                           pvipdays=60, lllang="es", lllimit="max")
        titulos_es = demanda.setdefault("titulos_es", {})
        for tema, titulo_en in en_de.items():
            enlace = (en.get(titulo_en, {}).get("langlinks") or [{}])[0].get("title")
            if enlace:
                titulos_es[tema] = enlace
        # 3) visitas en es.wikipedia, por tandas: los temas que aún no la tienen y la quinta parte que toca hoy
        visitas_es = demanda.setdefault("visitas_es", {})
        hoy = int(time.time() // 86400)
        toca = [t for i, t in enumerate(sorted(titulos_es)) if t in en_de and (t not in visitas_es or i % 5 == hoy % 5)]
        toca = sorted(toca, key=lambda t: t in visitas_es)[:90]  # primero los que faltan; como mucho 90 por pasada
        try:
            es = _wiki_paginas([titulos_es[t] for t in toca], "pageviews", api=WIKI_API_ES, hasta=hasta, pvipdays=30)
            for t in toca:
                v = _visitas(es.get(titulos_es[t]), minimo=10)
                if v:
                    visitas_es[t] = round(v[0], 1)
        except Exception as e:
            log.warning(f"Sin visitas nuevas de es.wikipedia ({str(e)[:80]}): se usan las guardadas.")
        temas = {}
        for tema, titulo_en in en_de.items():
            v_en = _visitas(en.get(titulo_en))
            if not v_en:
                continue
            base_en, reciente_en = v_en
            ratio = (reciente_en + 150.0) / (base_en + 150.0)  # +150: que un artículo pequeño no "se dispare" por ruido
            # sin visitas en español todavía: se estiman con lo que suele ser (≈ una octava parte de las de inglés)
            base_es = visitas_es.get(tema, 0.12 * base_en)
            base = base_es + PESO_EN_DEMANDA * base_en
            temas[tema] = {"base": round(base, 1), "reciente": round(base * ratio, 1), "ratio": round(ratio, 2)}
        if len(temas) < 30:
            raise RuntimeError(f"solo hay visitas de {len(temas)} temas")
        demanda.update(temas=temas, ts=time.time(),
                       mediana=round(statistics.median(d["base"] for d in temas.values()), 1))
        log.info(f"{len(temas)} temas medidos en {time.time() - t0:.0f} s "
       f"({len(visitas_es)} con visitas en español).")
    except Exception as e:
        log.warning(f"No se pudo actualizar la demanda ({str(e)[:120]}): se usa la última guardada.")
        if not demanda.get("temas"):
            return demanda
        demanda["ts"] = time.time() - (HORAS_DEMANDA - 3) * 3600  # se vuelve a intentar dentro de 3 h
    try:
        os.makedirs(os.path.dirname(RUTA_DEMANDA_LOCAL), exist_ok=True)
        _guardar_json(RUTA_DEMANDA if en_repo else RUTA_DEMANDA_LOCAL, demanda)
    except Exception as e:
        log.warning(f"No se pudo guardar la demanda: {e}")
    return demanda


def imprimir_tendencias(demanda, maximo=8):
    moda = sorted(temas_de_moda(demanda).items(), key=lambda kv: -kv[1])[:maximo]
    if moda:
        log.info("De moda ahora: " + ", ".join(f"{t} x{r:.1f}" for t, r in moda))
    elif (demanda or {}).get("temas"):
        log.info("Hoy no hay ningún tema disparado: se elige por demanda habitual.")
