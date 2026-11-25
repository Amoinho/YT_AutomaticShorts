# -*- coding: utf-8 -*-
"""Utilidades genéricas de texto (normalizar, limpiar, recortar, formatear números)."""

import re


def normalizar_texto(texto):
    if not texto:
        return ""
    texto = str(texto).lower()
    for a, b in {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u", "ñ": "n"}.items():
        texto = texto.replace(a, b)
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


_UNICODE_RARO = str.maketrans({"‐": "-", "‑": "-", "‒": "-", " ": " ", " ": " ", " ": " "})


def limpiar_texto(texto):
    """Espacios normalizados y sin guiones Unicode raros (gpt-oss usa '‑', que la fuente pinta como un cuadrado)."""
    if not texto:
        return ""
    return re.sub(r"\s+", " ", str(texto).translate(_UNICODE_RARO)).strip()


def sin_asteriscos(texto):
    return limpiar_texto(str(texto or "").replace("*", ""))


def recortar(texto, n):
    texto = limpiar_texto(texto)
    return texto if len(texto) <= n else texto[: n - 1].rstrip() + "…"


def fmt(n):
    return f"{n:,.0f}".replace(",", ".")
