# -*- coding: utf-8 -*-
"""Conexión a PostgreSQL (Neon) y migraciones del esquema.

La URL se busca en este orden: variable de entorno DATABASE_URL, archivo .env y credenciales/database_url.txt.
Se abre una conexión nueva por operación: el bot pasa minutos renderizando sin tocar la base de datos y Neon
suspende el compute tras 5 min sin uso, lo que cerraría una conexión que se mantuviera abierta.
"""

import logging
import os
import time
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bot.config import BASE_DIR, DIR_CREDENCIALES

log = logging.getLogger(__name__)

DIR_MIGRACIONES = os.path.join(BASE_DIR, "migraciones")
RUTA_DATABASE_URL = os.path.join(DIR_CREDENCIALES, "database_url.txt")
INTENTOS_CONEXION = 3


def url_base_datos():
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    ruta_env = os.path.join(BASE_DIR, ".env")
    if os.path.exists(ruta_env):
        with open(ruta_env, encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("DATABASE_URL="):
                    return linea.split("=", 1)[1].strip().strip('"')
    if os.path.exists(RUTA_DATABASE_URL):
        with open(RUTA_DATABASE_URL, encoding="utf-8") as f:
            return f.read().strip()
    raise RuntimeError("No hay DATABASE_URL (variable de entorno, .env o credenciales/database_url.txt)")


_migrado = False


@contextmanager
def conexion():
    """Conexión con filas como diccionarios; todo lo que se haga dentro va en una transacción (commit al salir,
    rollback si hay una excepción). La primera vez en cada ejecución aplica las migraciones pendientes."""
    global _migrado
    for intento in range(1, INTENTOS_CONEXION + 1):
        try:
            conn = psycopg.connect(url_base_datos(), connect_timeout=20, row_factory=dict_row, autocommit=True)
            break
        except psycopg.OperationalError as e:  # el compute puede estar arrancando tras estar suspendido
            if intento == INTENTOS_CONEXION:
                raise
            log.warning(f"No se pudo conectar a la base de datos (intento {intento}): {e}")
            time.sleep(3 * intento)
    try:
        if not _migrado:
            aplicar_migraciones(conn)
            _migrado = True
        with conn.transaction():
            yield conn
    finally:
        conn.close()


def aplicar_migraciones(conn):
    """Ejecuta, en orden y cada una en su transacción, los .sql de migraciones/ que aún no se hayan aplicado."""
    conn.execute("""CREATE TABLE IF NOT EXISTS esquema_migraciones (
                        version TEXT PRIMARY KEY, aplicada TIMESTAMPTZ NOT NULL DEFAULT now())""")
    aplicadas = {r["version"] for r in conn.execute("SELECT version FROM esquema_migraciones")}
    for archivo in sorted(f for f in os.listdir(DIR_MIGRACIONES) if f.endswith(".sql")):
        if archivo in aplicadas:
            continue
        with open(os.path.join(DIR_MIGRACIONES, archivo), encoding="utf-8") as f:
            sql = f.read()
        with conn.transaction():
            conn.execute(sql)
            conn.execute("INSERT INTO esquema_migraciones (version) VALUES (%s)", (archivo,))
        log.info(f"Migración aplicada: {archivo}")


def leer_estado(clave, defecto=None):
    with conexion() as conn:
        fila = conn.execute("SELECT valor FROM estado WHERE clave = %s", (clave,)).fetchone()
    return fila["valor"] if fila else defecto


def guardar_estado(clave, valor):
    with conexion() as conn:
        conn.execute("""INSERT INTO estado (clave, valor, actualizado) VALUES (%s, %s, now())
                        ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor, actualizado = now()""",
                     (clave, Jsonb(valor)))
