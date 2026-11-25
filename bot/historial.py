# -*- coding: utf-8 -*-
"""Historial de vídeos publicados (TXT legible, fuente de verdad) y estadísticas por vídeo (JSON)."""

import hashlib
import json
import os
import re
from datetime import datetime, timezone

from bot.catalogo.consultas import clave_personaje
from bot.catalogo.formatos import SERIE_DE_FORMATO, SERIES
from bot.catalogo.juegos import FORMATOS_JUEGOS
from bot.catalogo.personajes import PERSONAJES
from bot.config import RUTA_ARCHIVO, RUTA_LOG, RUTA_STATS, VERSION_MONTAJE
from bot.utils import normalizar_texto, recortar, sin_asteriscos


CLAVES_TXT = {
    "FECHA": "fecha", "ID_GUION": "id_guion", "VIDEO_ID": "video_id", "PERSONAJE": "personaje",
    "TITULO": "titulo", "TÍTULO": "titulo", "FORMATO": "formato", "RIVAL": "rival",
    "RESUMEN": "resumen", "SECUELA_DE": "secuela_de", "FRANQUICIA": "universo", "FUENTE": "fuente",
    "WIKI": "wiki", "MONTAJE": "montaje", "TEMATICA": "tematica", "TEMÁTICA": "tematica",
    "SERIE": "serie", "EPISODIO": "episodio",
    "VARIANTES": "variantes", "PUBLICA": "publica", "TENDENCIA": "tendencia",
}

REGLAS_FORMATO = [
    ("versus", [" vs ", " contra ", "luchara", "duelo", "quien ganaria", "enfrentaran"]),
    ("what_if", ["que pasaria si", "zombie", "virus", " y si "]),
    ("version_rota", ["version", "multivers"]),
    ("tragedia", ["traicion", "tragic", "peor dia"]),
    ("oscuro", ["oscur", "perturbador", "pesadilla", "aterrador"]),
    ("debilidad", ["debilidad"]),
    ("absurdo", ["absurd", "ridicul", "bizarr"]),
    ("poder_oculto", ["poder"]),
    ("curiosidades", ["curiosidad", "datos", "secreto", "no sabias", "no conocias"]),
]


def id_valido(video_id):
    return bool(video_id) and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(video_id)) is not None


def inferir_formato(v):
    """Formato de los vídeos antiguos (que no lo guardaban) a partir del título."""
    if v.get("formato"):
        return v["formato"]
    if clave_personaje(v.get("personaje")) not in PERSONAJES:
        return "nicho"
    t = f" {normalizar_texto((v.get('titulo') or '') + ' ' + (v.get('resumen') or ''))} "
    for formato, claves in REGLAS_FORMATO:
        if any(c in t for c in claves):
            return formato
    return "curiosidades"


def leer_historial():
    """Lee el TXT (incluidos los formatos antiguos) y devuelve los vídeos en orden cronológico."""
    lineas = []
    for ruta in (RUTA_ARCHIVO, RUTA_LOG):
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8", errors="replace") as f:
                lineas += f.read().splitlines() + ["-" * 40]

    videos, actual = [], None

    def cerrar():
        nonlocal actual
        if actual and actual.get("personaje"):
            videos.append(actual)
        actual = None

    for linea in lineas:
        s = linea.strip()
        if not s or s == "-":
            continue
        if re.fullmatch(r"[-=]{10,}", s):
            cerrar()
            continue
        m = re.match(r"^-?\s*Personaje:\s*(.+?)\s*\|\s*Curiosidades contadas:\s*(.*)$", s, re.IGNORECASE)
        if m:
            cerrar()
            videos.append({"personaje": m.group(1).strip(), "resumen": recortar(m.group(2), 300)})
            continue
        m = re.match(r"^([A-ZÁÉÍÓÚ_ ]{4,24}):\s*(.*)$", s)
        if m:
            clave, valor = m.group(1).strip(), m.group(2).strip()
            if clave == "ESCENA":
                if actual is not None:
                    actual.setdefault("escenas", []).append(valor)
                continue
            campo = CLAVES_TXT.get(clave)
            if campo is None:
                continue
            if campo in ("fecha", "personaje") and actual and actual.get(campo):
                cerrar()
            if actual is None:
                actual = {}
            actual[campo] = valor
            continue
        if actual is not None and re.match(r"^\d+[\.\)]\s", s):
            actual.setdefault("escenas", []).append(re.sub(r"^\d+[\.\)]\s*", "", s))
            continue
        m = re.match(r"^([^:|]{2,40}?)\s+-\s+(.{5,})$", s)
        if m and actual is None:
            videos.append({"personaje": m.group(1).strip(), "titulo": m.group(2).strip()})
    cerrar()

    vistos, resultado = set(), []
    for v in videos:
        vid = v.get("video_id", "")
        clave = vid if id_valido(vid) else (normalizar_texto(v.get("personaje")), normalizar_texto(v.get("titulo") or (v.get("resumen") or "")[:60]))
        if clave in vistos:
            continue
        vistos.add(clave)
        v["formato"] = inferir_formato(v)
        v["tematica"] = v.get("tematica") or ("videojuegos" if v["formato"] in FORMATOS_JUEGOS else "comics")
        for trozo in (v.get("variantes") or "").split(";"):  # "largo=medio; cta=encuesta" -> var_largo, var_cta
            if "=" in trozo:
                grupo, opcion = trozo.split("=", 1)
                v[f"var_{grupo.strip()}"] = opcion.strip()
        resultado.append(v)
    return resultado


def guardar_en_historial(datos, plan, video_id, publica=None):
    fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    id_guion = hashlib.sha256(f"{datos['personaje']}_{datos['titulo_youtube']}_{fecha}".encode("utf-8")).hexdigest()
    lineas = [
        f"FECHA: {fecha}",
        f"ID_GUION: {id_guion}",
        f"VIDEO_ID: {video_id}",
        f"PERSONAJE: {datos['personaje']}",
        f"FORMATO: {plan.get('formato') or 'desconocido'}",
        f"TEMATICA: {plan.get('tematica') or 'comics'}",
    ]
    if plan.get("rival"):
        lineas.append(f"RIVAL: {plan['rival']}")
    if plan.get("secuela_de"):
        lineas.append(f"SECUELA_DE: {plan['secuela_de']}")
    lineas.append(f"TITULO: {datos['titulo_youtube']}")
    if datos.get("fuente"):
        lineas.append(f"FUENTE: {datos['fuente']}")
    if plan.get("wiki"):
        lineas.append(f"WIKI: {plan['wiki']}")
    lineas.append(f"MONTAJE: {VERSION_MONTAJE}")
    if plan.get("variantes"):
        lineas.append("VARIANTES: " + "; ".join(f"{k}={v}" for k, v in plan["variantes"].items()))
    if plan.get("tendencia"):
        lineas.append(f"TENDENCIA: {plan['tendencia']}")
    if publica:  # hora (UTC) a la que YouTube lo hace público: la edad del vídeo se cuenta desde aquí
        lineas.append(f"PUBLICA: {publica:%Y-%m-%d %H:%M} UTC")
    if datos.get("serie"):
        lineas += [f"SERIE: {datos['serie']}", f"EPISODIO: {datos['episodio']}"]
    if datos.get("resumen"):
        lineas.append(f"RESUMEN: {datos['resumen']}")
    lineas += [f"ESCENA: {sin_asteriscos(e['texto'])}" for e in datos["escenas"]]
    lineas.append("----------------------------------------\n")

    prefijo = ""
    if os.path.exists(RUTA_LOG) and os.path.getsize(RUTA_LOG) > 0:
        with open(RUTA_LOG, "rb") as f:
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                prefijo = "\n"
    with open(RUTA_LOG, "a", encoding="utf-8") as f:
        f.write(prefijo + "\n".join(lineas))


def asignar_serie(datos, plan, videos):
    """Serie y número del vídeo según su formato ("¿Quién gana? #12"). El número es el mayor EPISODIO de esa serie
    en el historial + 1. Va en la insignia en pantalla y en la descripción; en el título ya no (v5): le quitaba
    sitio a lo que hace que alguien lo abra y los vídeos con serie en el título no sacaron más visitas."""
    serie = SERIE_DE_FORMATO.get(plan.get("formato")) if SERIES else None
    datos["titulo_youtube"] = re.sub(r"\s*\|[^|]*#\d+\s*$", "", datos["titulo_youtube"])  # por si el guion traía una
    if not serie:
        return datos
    previos = [int(v["episodio"]) for v in videos
               if v.get("serie") == serie and str(v.get("episodio", "")).strip().isdigit()]
    datos.update(serie=serie, episodio=max(previos, default=0) + 1)
    return datos


def cargar_stats():
    try:
        with open(RUTA_STATS, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def guardar_stats(stats):
    tmp = RUTA_STATS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, RUTA_STATS)


def aplicar_stats(videos, stats):
    for v in videos:
        s = stats.get(v.get("video_id", ""))
        if s and isinstance(s.get("views"), int):
            v["views"] = s["views"]
            v["likes"] = s.get("likes", 0)
            v["comentarios"] = s.get("comentarios", 0)
        if s and isinstance(s.get("pct_visto"), (int, float)):
            v["pct_visto"] = s["pct_visto"]
            v["seg_vistos"] = s.get("seg_vistos")
            v["ret_3s"] = s.get("ret_3s")
            v["curva"] = s.get("curva")
        if s and isinstance(s.get("enganche"), (int, float)):
            v["enganche"] = s["enganche"]
        if s and isinstance(s.get("subs"), (int, float)):
            v["subs"] = s["subs"]
            v["compartidos"] = s.get("compartidos", 0)


def edad_horas(v):
    """Horas desde que el vídeo es público. Los programados cuentan desde su hora de publicación (PUBLICA, en UTC);
    si todavía no ha salido, la edad es negativa y no entra en las estadísticas."""
    try:
        if v.get("publica"):
            publica = datetime.strptime(v["publica"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - publica).total_seconds() / 3600
        return (datetime.now() - datetime.strptime(v.get("fecha", ""), "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
    except Exception:
        return 9999.0
