# -*- coding: utf-8 -*-
"""Cliente de Groq: llamadas con salida JSON estricta, reintentos por límite de tokens y modelo de reserva."""

import logging
import asyncio
import json
import re

from bot.config import ESFUERZO_RAZONAMIENTO, GROQ_API_KEY, MAX_TOKENS_GUION, MODELO_GUION
from bot.guion.prompts import ESQUEMA_GUION

log = logging.getLogger(__name__)


_cliente_groq = None


def cliente_groq():
    global _cliente_groq
    if _cliente_groq is None:
        if not GROQ_API_KEY:
            raise RuntimeError("Falta GROQ_API_KEY: pégala al principio de tiktokauto_friki.py.")
        from groq import Groq
        _cliente_groq = Groq(api_key=GROQ_API_KEY, max_retries=1)
    return _cliente_groq


def llamar_groq(mensajes, modelo=None, esquema=None, nombre="guion_short", max_tokens=None, temperatura=0.85):
    modelo = modelo or MODELO_GUION
    kwargs = {
        "model": modelo,
        "messages": mensajes,
        "temperature": temperatura,
        "max_completion_tokens": max_tokens or MAX_TOKENS_GUION,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": nombre, "strict": True, "schema": esquema or ESQUEMA_GUION}},
    }
    if modelo.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = ESFUERZO_RAZONAMIENTO
        kwargs["include_reasoning"] = False
    return cliente_groq().chat.completions.create(**kwargs)


def espera_por_limite(error):
    """Segundos que Groq pide esperar en un error 429 («Please try again in 7.66s»). None si no es un límite
    por minuto (otro error, o una petición demasiado grande, que esperando no se arregla)."""
    texto = str(error)
    if ("429" not in texto and "rate limit" not in texto.lower()) or "too large" in texto.lower():
        return None
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?([\d.]+)s", texto)
    if not m:
        return 30.0
    return 3600 * int(m.group(1) or 0) + 60 * int(m.group(2) or 0) + float(m.group(3))


async def pedir_a_groq(mensajes, modelos, **kwargs):
    """Llama al primer modelo de la lista. Si está saturado (8.000 tokens/minuto), pasa al siguiente —cada modelo
    tiene su propio límite— o, si no queda otro, espera lo que pide Groq (hasta 75 s) y repite.
    Devuelve (respuesta, modelo usado)."""
    ultimo_error = None
    for k, modelo in enumerate(modelos):
        for _ in range(3):
            try:
                return llamar_groq(mensajes, modelo=modelo, **kwargs), modelo
            except Exception as e:
                ultimo_error = e
                espera = espera_por_limite(e)
                hay_reserva = k < len(modelos) - 1
                if espera is None or espera > 75 or (hay_reserva and espera > 10):
                    break
                log.info(f"Límite de tokens por minuto de Groq: espero {espera:.0f} s.")
                await asyncio.sleep(espera + 1.0)
    raise ultimo_error


def imprimir_uso(respuesta):
    uso = getattr(respuesta, "usage", None)
    if not uso:
        return
    detalles = getattr(uso, "completion_tokens_details", None)
    razonamiento = getattr(detalles, "reasoning_tokens", None) if detalles else None
    extra = f" (razonamiento {razonamiento})" if razonamiento else ""
    log.info(f"Tokens: entrada {uso.prompt_tokens} · salida {uso.completion_tokens}{extra} · total {uso.total_tokens}")


def extraer_json(texto):
    if not texto:
        return None
    for candidato in (texto, texto.replace("```json", "").replace("```", "").strip()):
        try:
            return json.loads(candidato)
        except Exception:
            pass
    match = re.search(r"\{.*\}", texto, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except Exception:
            pass
    return None
