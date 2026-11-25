# -*- coding: utf-8 -*-
"""Pasa el historial antiguo (TXT + JSON de historial/) a PostgreSQL y comprueba que no se pierde nada.

Uso: python scripts/migrar_historial.py [--forzar]
  Sin --forzar no hace nada si la tabla videos ya tiene datos. Con --forzar la vacía y migra de nuevo.
Todo va en una transacción: si algo falla o la comprobación no cuadra, la base de datos queda como estaba.
"""

import json
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

from psycopg.types.json import Jsonb  # noqa: E402

from bot.catalogo.consultas import clave_personaje  # noqa: E402
from bot.catalogo.juegos import FORMATOS_JUEGOS  # noqa: E402
from bot.catalogo.personajes import PERSONAJES  # noqa: E402
from bot.db import conexion  # noqa: E402
from bot.historial import _fila_a_video, CAMPOS_STATS, id_valido  # noqa: E402
from bot.utils import normalizar_texto, recortar  # noqa: E402

RUTAS_TXT = ("historial/historial_antiguo.txt", "historial/historial_friki.txt")
RUTA_STATS = "historial/estadisticas.json"
RUTAS_DEMANDA = ("historial/demanda.json", "cache/demanda.json")

CLAVES_TXT = {
    "FECHA": "fecha", "ID_GUION": "id_guion", "VIDEO_ID": "video_id", "PERSONAJE": "personaje",
    "TITULO": "titulo", "TÍTULO": "titulo", "FORMATO": "formato", "RIVAL": "rival",
    "RESUMEN": "resumen", "SECUELA_DE": "secuela_de", "FRANQUICIA": "universo", "FUENTE": "fuente",
    "WIKI": "wiki", "MONTAJE": "montaje", "TEMATICA": "tematica", "TEMÁTICA": "tematica",
    "SERIE": "serie", "EPISODIO": "episodio",
    "VARIANTES": "variantes", "PUBLICA": "publica", "TENDENCIA": "tendencia",
}

# Los vídeos más antiguos no guardaban el formato: se deduce del título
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


def inferir_formato(v):
    if v.get("formato"):
        return v["formato"]
    if clave_personaje(v.get("personaje")) not in PERSONAJES:
        return "nicho"
    t = f" {normalizar_texto((v.get('titulo') or '') + ' ' + (v.get('resumen') or ''))} "
    for formato, claves in REGLAS_FORMATO:
        if any(c in t for c in claves):
            return formato
    return "curiosidades"


def leer_historial_txt():
    """El lector del TXT que usaba el bot (incluidos los formatos más antiguos)."""
    lineas = []
    for ruta in RUTAS_TXT:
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
        clave = vid if id_valido(vid) else (normalizar_texto(v.get("personaje")),
                                            normalizar_texto(v.get("titulo") or (v.get("resumen") or "")[:60]))
        if clave in vistos:
            continue
        vistos.add(clave)
        v["formato"] = inferir_formato(v)
        v["tematica"] = v.get("tematica") or ("videojuegos" if v["formato"] in FORMATOS_JUEGOS else "comics")
        resultado.append(v)
    return resultado


def variantes_dict(texto):
    out = {}
    for trozo in (texto or "").split(";"):
        if "=" in trozo:
            grupo, opcion = trozo.split("=", 1)
            out[grupo.strip()] = opcion.strip()
    return out


def migrar(conn, videos, stats, demanda):
    for v in videos:
        fila = conn.execute("""
            INSERT INTO videos (youtube_id, id_guion, fecha, publica, personaje, formato, tematica, rival, secuela_de,
                                universo, titulo, fuente, wiki, resumen, montaje, serie, episodio, tendencia, variantes)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (v.get("video_id") if id_valido(v.get("video_id")) else None, v.get("id_guion"), v["fecha"],
             v["publica"].replace(" UTC", "+00") if v.get("publica") else None,
             v["personaje"], v["formato"], v["tematica"], v.get("rival"), v.get("secuela_de"), v.get("universo"),
             v.get("titulo"), v.get("fuente"), v.get("wiki"), v.get("resumen"), v.get("montaje"), v.get("serie"),
             int(v["episodio"]) if v.get("episodio") else None, v.get("tendencia"),
             Jsonb(variantes_dict(v.get("variantes"))))).fetchone()
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO escenas (video_id, orden, texto) VALUES (%s, %s, %s)",
                            [(fila["id"], i, t) for i, t in enumerate(v.get("escenas", []), 1)])
    with conn.cursor() as cur:
        cur.executemany(f"""
            INSERT INTO estadisticas (youtube_id, {", ".join(CAMPOS_STATS)}, actualizado, retencion_actualizada)
            VALUES (%s, {", ".join(["%s"] * len(CAMPOS_STATS))}, to_timestamp(%s), to_timestamp(%s))""",
            [(vid, *[Jsonb(s[c]) if c == "curva" and s.get(c) is not None else s.get(c) for c in CAMPOS_STATS],
              s.get("ts"), s.get("ret_ts")) for vid, s in stats.items()])
        cur.executemany("""INSERT INTO visitas_diarias (youtube_id, fecha, views, likes, comentarios)
                           VALUES (%s, to_timestamp(%s)::date, %s, %s, %s)""",
                        [(vid, s["ts"], s["views"], s.get("likes"), s.get("comentarios"))
                         for vid, s in stats.items() if isinstance(s.get("views"), int) and s.get("ts")])
    if demanda:
        conn.execute("INSERT INTO estado (clave, valor) VALUES ('demanda', %s)", (Jsonb(demanda),))


def comprobar(conn, videos, stats, demanda):
    """Lee lo migrado con las mismas funciones que usa el bot y lo compara con el origen. Devuelve los errores."""
    errores = []
    filas = conn.execute("""SELECT v.*, COALESCE(ARRAY(SELECT texto FROM escenas e WHERE e.video_id = v.id
                                                      ORDER BY orden), '{}') AS escenas
                            FROM videos v ORDER BY v.id""").fetchall()
    en_sql = [_fila_a_video(f) for f in filas]
    if len(en_sql) != len(videos):
        errores.append(f"vídeos: {len(videos)} en el TXT y {len(en_sql)} en SQL")
    for original, migrado in zip(videos, en_sql):
        esperado = {**original, **{f"var_{k}": o for k, o in variantes_dict(original.get("variantes")).items()}}
        esperado.setdefault("escenas", [])
        for campo in set(esperado) | set(migrado):
            if campo == "variantes":  # JSONB no conserva el orden de las claves: se compara como diccionario
                if variantes_dict(esperado.get(campo)) != variantes_dict(migrado.get(campo)):
                    errores.append(f"{original.get('video_id')} · variantes")
                continue
            if str(esperado.get(campo)) != str(migrado.get(campo)):
                errores.append(f"{original.get('video_id')} · {campo}: {esperado.get(campo)!r} != {migrado.get(campo)!r}")
    filas = {f["youtube_id"]: f for f in conn.execute("SELECT * FROM estadisticas")}
    for vid, s in stats.items():
        for c in CAMPOS_STATS:
            if s.get(c) != filas[vid][c]:
                errores.append(f"stats {vid} · {c}: {s.get(c)!r} != {filas[vid][c]!r}")
        for clave, col in (("ts", "actualizado"), ("ret_ts", "retencion_actualizada")):
            if s.get(clave) and abs(filas[vid][col].timestamp() - s[clave]) > 1:
                errores.append(f"stats {vid} · {clave}")
    if demanda:
        guardada = conn.execute("SELECT valor FROM estado WHERE clave = 'demanda'").fetchone()["valor"]
        if guardada != json.loads(json.dumps(demanda)):
            errores.append("demanda distinta")
    return errores


def main():
    videos = leer_historial_txt()
    with open(RUTA_STATS, encoding="utf-8") as f:
        stats = json.load(f)
    demandas = []
    for ruta in RUTAS_DEMANDA:
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                demandas.append(json.load(f))
    demanda = max(demandas, key=lambda d: d.get("ts", 0)) if demandas else None
    print(f"Origen: {len(videos)} vídeos, {sum(len(v.get('escenas', [])) for v in videos)} escenas, "
          f"{len(stats)} con estadísticas, demanda: {'sí' if demanda else 'no'}")

    with conexion() as conn:
        ya = conn.execute("SELECT count(*) AS n FROM videos").fetchone()["n"]
        if ya and "--forzar" not in sys.argv:
            print(f"La tabla videos ya tiene {ya} filas: no se migra nada (usa --forzar para rehacerlo).")
            return 1
        conn.execute("TRUNCATE videos, escenas, estadisticas, visitas_diarias, estado RESTART IDENTITY")
        migrar(conn, videos, stats, demanda)
        errores = comprobar(conn, videos, stats, demanda)
        if errores:
            print(f"La comprobación no cuadra ({len(errores)} diferencias); no se guarda nada:")
            print("\n".join(f"  {e}" for e in errores[:30]))
            raise SystemExit(1)  # sale del bloque con excepción: rollback
        print("Comprobación correcta: todos los campos coinciden. Migración guardada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
