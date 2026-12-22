"""Conexión a PostgreSQL (Neon) y migraciones.

Se abre una conexión por operación: Neon suspende el compute tras 5 min sin uso y un render tarda más.
"""

import logging
import os
import time
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from bot.config import BASE_DIR, DATABASE_URL

log = logging.getLogger(__name__)

DIR_MIGRACIONES = os.path.join(BASE_DIR, "migraciones")
INTENTOS_CONEXION = 3
SOLO_LECTURA = False   # main.py lo activa en las pruebas: ni migraciones ni escrituras


def url_base_datos():
    if not DATABASE_URL:
        raise RuntimeError("Falta DATABASE_URL (ponla en .env o en los Secrets de GitHub).")
    return DATABASE_URL


_migrado = False


@contextmanager
def conexion():
    """Todo lo de dentro va en una transacción. La primera vez aplica las migraciones pendientes."""
    global _migrado
    for intento in range(1, INTENTOS_CONEXION + 1):
        try:
            conn = psycopg.connect(url_base_datos(), connect_timeout=20, row_factory=dict_row, autocommit=True)
            break
        except psycopg.OperationalError as e:  # Neon tarda un poco en despertar
            if intento == INTENTOS_CONEXION:
                raise
            log.warning(f"No se pudo conectar a la base de datos (intento {intento}): {e}")
            time.sleep(3 * intento)
    try:
        if SOLO_LECTURA:
            conn.read_only = True
        elif not _migrado:
            aplicar_migraciones(conn)
            _migrado = True
        with conn.transaction():
            yield conn
    finally:
        conn.close()


def aplicar_migraciones(conn):
    """Aplica los .sql de migraciones/ que falten, cada uno en su transacción."""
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
