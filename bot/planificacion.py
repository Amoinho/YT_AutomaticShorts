# -*- coding: utf-8 -*-
"""Elección del tema, formato y variantes de cada vídeo.

Combina la popularidad del catálogo, las tendencias de Wikipedia y las visitas reales del canal
(puntuación por vídeo y multiplicadores por personaje/formato), con una parte de exploración."""

import math
import re
import statistics
from collections import defaultdict

from bot.catalogo.consultas import clave_personaje, tematica_de
from bot.catalogo.formatos import FORMATOS
from bot.catalogo.juegos import FORMATOS_JUEGOS, JUEGOS, TENDENCIA_JUEGOS
from bot.catalogo.personajes import BOOST_TENDENCIA, NICHO, PERSONAJES, PESO_TIER, RIVALES_FAMOSOS, TENDENCIA
from bot.config import (
    COOLDOWN_PERSONAJE, COOLDOWN_TENDENCIA, DEMANDA, ESCENAS_POR_LARGO, HORAS_MIN_STATS, MIN_VIDEOS_STATS,
    MIN_VIDEOS_TEMATICA, PESO_ENGANCHE, PROB_EXPLORACION, PROB_NICHO, PROB_SECUELA, PROB_TENDENCIA, PROB_VIDEOJUEGOS,
    rng, TOTAL_ESCENAS, VARIANTES,
)
from bot.historial import edad_horas
from bot.investigacion.demanda import temas_de_moda
from bot.utils import fmt, normalizar_texto, recortar


def videos_con_stats(videos):
    return [v for v in videos if isinstance(v.get("views"), int) and edad_horas(v) >= HORAS_MIN_STATS]


def puntuacion_video(v, media_enganche, suelo=0):
    """Log-visitas + el enganche respecto a la media del canal (convertido a log-visitas con PESO_ENGANCHE).
    El enganche depende del gancho y del tema, no de la suerte del día, así que separa antes lo bueno de lo malo.
    'suelo': un vídeo que YouTube no llegó a repartir (16 visitas el 11-nov) no es culpa del tema; sin suelo
    hundía él solo a su personaje y a su formato."""
    p = math.log1p(max(v["views"], suelo))
    if media_enganche is not None and isinstance(v.get("enganche"), (int, float)):
        p += PESO_ENGANCHE * (v["enganche"] - media_enganche)
    return p


def multiplicadores(videos, campo):
    """Cuánto rinde cada personaje/formato/variante respecto a la media del canal (media suavizada de
    puntuacion_video). x1.0 = normal, x2.0 = suele sacar ~el doble. Con pocos datos se queda cerca de 1."""
    datos = videos_con_stats(videos)
    if len(datos) < MIN_VIDEOS_STATS:
        return {}
    enganches = [v["enganche"] for v in datos if isinstance(v.get("enganche"), (int, float))]
    media_eng = statistics.mean(enganches) if len(enganches) >= 5 else None
    suelo = 0.25 * statistics.median(v["views"] for v in datos)
    puntos = [(v, puntuacion_video(v, media_eng, suelo)) for v in datos]
    media = sum(p for _, p in puntos) / len(puntos)
    grupos = defaultdict(list)
    for v, p in puntos:
        clave = clave_personaje(v.get("personaje")) if campo == "personaje" else v.get(campo)
        if clave:
            grupos[clave].append(p)
    return {k: max(0.35, min(3.0, math.exp((sum(l) + 2.0 * media) / (len(l) + 2.0) - media)))
            for k, l in grupos.items()}


def imprimir_resumen(videos, detallado=False):
    datos = videos_con_stats(videos)
    if not datos:
        print("   ℹ️ Aún no hay visitas registradas: el bot elegirá temas por popularidad general.")
        return
    vistas = sorted(v["views"] for v in datos)
    print(f"   📊 {len(datos)} vídeos con datos · mediana {fmt(statistics.median(vistas))} visitas · récord {fmt(vistas[-1])}")
    for v in sorted(datos, key=lambda x: x["views"], reverse=True)[: (10 if detallado else 3)]:
        print(f"      🔥 {fmt(v['views']):>9} · {v.get('formato', '?'):<13} · {recortar(v.get('titulo') or v.get('personaje'), 60)}")
    con_ret = [v for v in datos if isinstance(v.get("pct_visto"), (int, float))]
    con_eng = [v for v in datos if isinstance(v.get("enganche"), (int, float))]
    if con_eng:
        print(f"   👆 Enganche: el {100 * statistics.median(v['enganche'] for v in con_eng):.0f} % no desliza al empezar "
              f"({len(con_eng)} vídeos). Es lo que más predice las visitas: el gancho y el primer segundo.")
    if con_ret:
        print(f"   ⏱️ Retención: de media se ve el {statistics.median(v['pct_visto'] for v in con_ret):.0f} % del vídeo "
              f"({len(con_ret)} vídeos con datos)")
    if not detallado:
        return

    def enganche_txt(lista):
        e = [x["enganche"] for x in lista if isinstance(x.get("enganche"), (int, float))]
        return f"{100 * statistics.median(e):.0f} % enganche" if e else "enganche ?"

    if con_ret:
        print("   Retención por vídeo (enganche · % visto · % que sigue a los 3 s · curva cada 10 %):")
        for v in sorted(con_ret, key=lambda x: -(x.get("enganche") or 0))[:12]:
            eng = f"{100 * v['enganche']:>3.0f} %" if isinstance(v.get("enganche"), (int, float)) else "  ? "
            r3 = f"{v['ret_3s']:>3} %" if isinstance(v.get("ret_3s"), (int, float)) else "  ? "
            curva = " ".join(str(x) for x in (v.get("curva") or []))
            print(f"      {eng} · {v['pct_visto']:>5.1f} % · {r3} · "
                  f"{recortar(v.get('titulo') or v.get('personaje'), 40):<40} {curva}")
    por_version = defaultdict(list)
    for v in datos:
        por_version[v.get("montaje") or "v1"].append(v)
    if len(por_version) > 1:
        print("   Comparación por versión del montaje (mediana):")
        for ver, l in sorted(por_version.items()):
            ret = [x["pct_visto"] for x in l if isinstance(x.get("pct_visto"), (int, float))]
            print(f"      {ver}: {fmt(statistics.median(x['views'] for x in l))} visitas · {enganche_txt(l)} · "
                  f"{(f'{statistics.median(ret):.0f} % visto') if ret else '% visto ?'}  ({len(l)} vídeos)")
    por_tematica = defaultdict(list)
    for v in datos:
        por_tematica[v.get("tematica") or "comics"].append(v["views"])
    if len(por_tematica) > 1:
        print("   Mediana de visitas por temática:")
        for t, l in sorted(por_tematica.items(), key=lambda kv: -statistics.median(kv[1])):
            print(f"      {t:<13} {fmt(statistics.median(l)):>9}  ({len(l)} vídeos)")
    por_formato = defaultdict(list)
    for v in datos:
        por_formato[v.get("formato", "?")].append(v)
    print("   Mediana por formato:")
    for f, l in sorted(por_formato.items(), key=lambda kv: -statistics.median(x["views"] for x in kv[1])):
        print(f"      {f:<15} {fmt(statistics.median(x['views'] for x in l)):>9} visitas · {enganche_txt(l)}  ({len(l)} vídeos)")
    mult = multiplicadores(videos, "personaje")
    if mult:
        mejores = sorted(mult.items(), key=lambda kv: -kv[1])[:8]
        print("   Personajes que el bot priorizará: " + ", ".join(f"{k} x{m:.1f}" for k, m in mejores))
    for grupo in VARIANTES:  # el test A/B continuo: qué opción de cada variante rinde más
        por_opcion = defaultdict(list)
        for v in datos:
            if v.get(f"var_{grupo}"):
                por_opcion[v[f"var_{grupo}"]].append(v)
        if len(por_opcion) > 1:
            print(f"   Variante «{grupo}»: " + " · ".join(
                f"{o} {fmt(statistics.median(x['views'] for x in l))} visitas, {enganche_txt(l)} ({len(l)})"
                for o, l in sorted(por_opcion.items(), key=lambda kv: -statistics.median(x["views"] for x in kv[1]))))
    de_moda = [v for v in datos if v.get("tendencia")]
    if de_moda and len(de_moda) < len(datos):
        resto = [v for v in datos if not v.get("tendencia")]
        print(f"   Temas de moda: {fmt(statistics.median(v['views'] for v in de_moda))} visitas de mediana "
              f"({len(de_moda)} vídeos) frente a {fmt(statistics.median(v['views'] for v in resto))} del resto.")
    con_subs = [v for v in datos if isinstance(v.get("subs"), (int, float))]
    if con_subs:
        print("   Vídeos que más suscriptores trajeron: " + " · ".join(
            f"{recortar(v.get('titulo') or v.get('personaje'), 34)} (+{v['subs']})"
            for v in sorted(con_subs, key=lambda x: -x["subs"])[:4]))


def eleccion_ponderada(pesos):
    items = [(k, w) for k, w in pesos.items() if w > 0]
    if not items:
        return None
    r = rng.uniform(0, sum(w for _, w in items))
    acumulado = 0.0
    for k, w in items:
        acumulado += w
        if r <= acumulado:
            return k
    return items[-1][0]


def elegir_rival(personaje, videos):
    usados = {clave_personaje(v.get("rival")) for v in videos
              if v.get("rival") and clave_personaje(v.get("personaje")) == personaje}
    famosos = [r for r in RIVALES_FAMOSOS.get(personaje, []) if r in PERSONAJES and r not in usados]
    if famosos and rng.random() < 0.75:  # los duelos que la gente discute de verdad, primero
        return rng.choice(famosos)
    universo = PERSONAJES.get(personaje, ("Marvel",))[0]
    mismo_universo = rng.random() < 0.8  # del mismo universo suelen haberse enfrentado de verdad: menos inventos
    for mismo in (mismo_universo, not mismo_universo):  # si en su universo no hay nadie (The Boys), del otro lado
        pesos = {n: PESO_TIER[t] for n, (u, t, _) in PERSONAJES.items()
                 if n != personaje and t in ("S", "A") and (u == universo) == mismo and n not in usados}
        rival = eleccion_ponderada(pesos)
        if rival:
            return rival
    return rng.choice([n for n in PERSONAJES if n != personaje])


def candidato_secuela(videos):
    """Vídeo reciente que ha reventado (>=2.5x la mediana del canal) y que aún no tiene Parte 2."""
    datos = videos_con_stats(videos)
    if len(datos) < MIN_VIDEOS_STATS:
        return None
    mediana = statistics.median(v["views"] for v in datos)
    con_secuela = {normalizar_texto(v.get("secuela_de")) for v in videos if v.get("secuela_de")}
    candidatos = [v for v in datos
                  if edad_horas(v) <= 240 and v["views"] >= max(3000, 2.5 * mediana)
                  and normalizar_texto(v.get("titulo")) not in con_secuela]
    return max(candidatos, key=lambda v: v["views"]) if candidatos else None


def prob_videojuegos(videos, explorar):
    """PROB_VIDEOJUEGOS al principio; cuando ya hay vídeos de las dos temáticas, se inclina hacia la que rinde más."""
    if explorar:
        return PROB_VIDEOJUEGOS
    datos = videos_con_stats(videos)
    if min(sum(1 for v in datos if v.get("tematica") == t) for t in ("comics", "videojuegos")) < MIN_VIDEOS_TEMATICA:
        return PROB_VIDEOJUEGOS
    m = multiplicadores(videos, "tematica")
    a, b = PROB_VIDEOJUEGOS * m.get("videojuegos", 1.0), (1 - PROB_VIDEOJUEGOS) * m.get("comics", 1.0)
    return max(0.2, min(0.65, a / (a + b)))


def factor_tendencia(ratio):
    """Empujón (o freno) por tendencia: x1,7 de visitas -> x2,2 de peso; x3 o más -> x5,2; a la baja, hasta x0,65."""
    return min(3.0, max(0.75, ratio or 1.0)) ** 1.5


def peso_tema(tema, tier, demanda, empujon_manual=()):
    """Peso de un tema al sortear: su demanda real (visitas de Wikipedia) por su tendencia. Sin datos, su tier."""
    d = ((demanda or {}).get("temas") or {}).get(tema)
    if d and isinstance(d.get("base"), (int, float)):
        mediana = (demanda.get("mediana") or 300.0) + 80.0
        peso = max(0.35, min(9.0, 2.0 * ((d["base"] + 80.0) / mediana) ** 0.5)) * factor_tendencia(d.get("ratio"))
    else:
        peso = PESO_TIER[tier]
    return peso * (BOOST_TENDENCIA if tema in empujon_manual else 1.0)


def tema_de_moda(videos, demanda, tematica=None):
    """Sortea un tema de moda (más peso cuanto mayor es el pico y más gente lo busca). No repite el de los últimos
    COOLDOWN_TENDENCIA vídeos ni uno que ya lleve 4 de los últimos 12: subirse a la ola, no quemarla."""
    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_TENDENCIA:]}
    ultimos = [clave_personaje(v.get("personaje")) for v in videos[-12:]]
    temas = (demanda or {}).get("temas") or {}
    pesos = {t: (ratio - 1.0) * math.sqrt(temas[t]["reciente"]) for t, ratio in temas_de_moda(demanda).items()
             if t not in recientes and ultimos.count(t) < 4
             and (tematica is None or tematica_de(t) == tematica)}
    return eleccion_ponderada(pesos)


def elegir_variantes(videos, explorar=False):
    """Sortea una opción de cada grupo de VARIANTES; con datos, las que rinden más pesan más."""
    elegidas = {}
    for grupo, opciones in VARIANTES.items():
        mult = {} if explorar else multiplicadores(videos, f"var_{grupo}")
        elegidas[grupo] = (eleccion_ponderada({o: w * mult.get(o, 1.0) for o, w in opciones.items()})
                           or next(iter(opciones)))
    return elegidas


def formato_juego(plan, videos, mult_f, forzar=None):
    plan["tematica"] = "videojuegos"
    con_historia = JUEGOS[plan["personaje"]][4]
    if forzar in FORMATOS_JUEGOS:
        plan["formato"] = forzar
        return plan
    ultimos = [v.get("formato") for v in videos[-2:]]
    hechos = {(clave_personaje(v.get("personaje")), v.get("formato")) for v in videos}
    pesos_f = {}
    for clave, f in FORMATOS_JUEGOS.items():
        if f.get("solo_con_historia") and not con_historia:
            continue
        w = f["peso"] * mult_f.get(clave, 1.0)
        if clave in ultimos:
            w *= 0.35
        if (plan["personaje"], clave) in hechos:
            w *= 0.3
        pesos_f[clave] = w
    plan["formato"] = eleccion_ponderada(pesos_f) or "vj_curiosidades"
    return plan


def formato_comic(plan, videos, mult_f, forzar=None):
    plan["tematica"] = "comics"
    if forzar in FORMATOS or forzar == "nicho":
        plan["formato"] = forzar
    else:
        ultimos = [v.get("formato") for v in videos[-2:]]
        hechos = {(clave_personaje(v.get("personaje")), v.get("formato")) for v in videos}
        usados = {clave_personaje(v.get("rival")) for v in videos
                  if v.get("rival") and clave_personaje(v.get("personaje")) == plan["personaje"]}
        pesos_f = {}
        for clave, f in FORMATOS.items():
            w = f["peso"] * mult_f.get(clave, 1.0)
            if clave in ultimos:
                w *= 0.35
            if (plan["personaje"], clave) in hechos and clave != "versus":
                w *= 0.3
            if clave == "versus" and any(r not in usados for r in RIVALES_FAMOSOS.get(plan["personaje"], [])):
                w *= 1.4  # le queda un duelo de los que la gente discute de verdad
            pesos_f[clave] = w
        plan["formato"] = eleccion_ponderada(pesos_f) or "curiosidades"
    if plan["formato"] == "versus":
        plan["rival"] = elegir_rival(plan["personaje"], videos)
    return plan


def planificar_juego(videos, plan, mult_p, mult_f, demanda=None):
    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {tema: peso_tema(tema, tier, demanda, TENDENCIA_JUEGOS) * mult_p.get(tema, 1.0)
             for tema, (_, tier, _, _, _) in JUEGOS.items() if tema not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(JUEGOS))
    return formato_juego(plan, videos, mult_f)


def planificar_video(videos, forzar_tematica=None, demanda=None, forzar_tema=None, forzar_formato=None):
    explorar = rng.random() < PROB_EXPLORACION
    mult_p = {} if explorar else multiplicadores(videos, "personaje")
    mult_f = {} if explorar else multiplicadores(videos, "formato")
    variantes = elegir_variantes(videos, explorar)
    plan = {"personaje": None, "formato": None, "rival": None, "secuela_de": None, "parte": None,
            "exploracion": explorar, "tematica": "comics", "tendencia": None, "variantes": variantes,
            "n_escenas": ESCENAS_POR_LARGO.get(variantes.get("largo"), TOTAL_ESCENAS)}

    if forzar_tema:  # --tema: para pruebas
        plan["personaje"] = clave_personaje(forzar_tema)
        if plan["personaje"] in JUEGOS:
            return formato_juego(plan, videos, mult_f, forzar_formato)
        if plan["personaje"] not in PERSONAJES and forzar_formato not in FORMATOS:
            forzar_formato = "nicho"
        return formato_comic(plan, videos, mult_f, forzar_formato)
    if forzar_tematica == "videojuegos" and forzar_formato is None and (explorar or rng.random() >= PROB_TENDENCIA):
        return planificar_juego(videos, plan, mult_p, mult_f, demanda)

    secuela = None if explorar else candidato_secuela(videos)
    if secuela and forzar_tematica is None and rng.random() < PROB_SECUELA:
        m = re.search(r"\(Parte (\d+)\)", secuela.get("titulo", ""), re.IGNORECASE)
        es_juego = secuela.get("formato") in FORMATOS_JUEGOS
        formato = secuela.get("formato") if secuela.get("formato") in (FORMATOS_JUEGOS if es_juego else FORMATOS) \
            else ("vj_curiosidades" if es_juego else "curiosidades")
        plan.update(personaje=clave_personaje(secuela["personaje"]), formato=formato,
                    secuela_de=secuela.get("titulo"), parte=(int(m.group(1)) + 1) if m else 2,
                    tematica="videojuegos" if es_juego else "comics")
        if formato == "versus":
            plan["rival"] = elegir_rival(plan["personaje"], videos)
        return plan

    # Lo que está de moda ahora mismo (tráiler, estreno, lanzamiento): la gente ya lo está buscando
    if DEMANDA and not explorar and rng.random() < PROB_TENDENCIA:
        tema = tema_de_moda(videos, demanda, forzar_tematica)
        if tema:
            plan.update(personaje=tema, tendencia=round(temas_de_moda(demanda)[tema], 2))
            return (formato_juego if tema in JUEGOS else formato_comic)(plan, videos, mult_f, forzar_formato)

    if forzar_tematica == "videojuegos" or (forzar_tematica is None
                                            and rng.random() < prob_videojuegos(videos, explorar)):
        return planificar_juego(videos, plan, mult_p, mult_f, demanda)

    if forzar_formato is None and rng.random() < max(0.04, min(0.25, PROB_NICHO * mult_f.get("nicho", 1.0))):
        usados = {normalizar_texto(v.get("personaje")) for v in videos}
        libres = [n for n in NICHO if normalizar_texto(n) not in usados]
        if libres:  # agotados los de culto, sigue con los personajes de siempre
            plan.update(formato="nicho", personaje=rng.choice(libres))
            return plan

    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {nombre: peso_tema(nombre, tier, demanda, TENDENCIA) * mult_p.get(nombre, 1.0)
             for nombre, (_, tier, _) in PERSONAJES.items() if nombre not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(PERSONAJES))
    return formato_comic(plan, videos, mult_f, forzar_formato)
