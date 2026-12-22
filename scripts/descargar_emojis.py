"""Descarga en assets/emojis los dibujos de Noto Emoji que usan los acertijos y las pantallas (se ejecuta una vez).

Uso: python scripts/descargar_emojis.py
"""
import io
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from bot.shorts.ajustes import DIR_EMOJIS  # noqa: E402
from bot.shorts.emojis import ACERTIJOS, archivo, separar  # noqa: E402

URL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/v2.047/png/512/"
INTERFAZ = "🎮👇🏆🔥"   # los que se usan fuera de los acertijos


def descargar(emoji):
    ruta = os.path.join(DIR_EMOJIS, archivo(emoji))
    if os.path.exists(ruta):
        return None
    r = requests.get(URL + archivo(emoji), timeout=30)
    if r.status_code != 200:
        return f"{emoji} ({archivo(emoji)}): HTTP {r.status_code}"
    Image.open(io.BytesIO(r.content)).convert("RGBA").resize((256, 256), Image.Resampling.LANCZOS).save(ruta, optimize=True)
    return None


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(DIR_EMOJIS, exist_ok=True)
    usados = {e for lista in ACERTIJOS.values() for _, texto, _ in lista for e in separar(texto)} | set(INTERFAZ)
    with ThreadPoolExecutor(8) as ex:
        fallos = [f for f in ex.map(descargar, sorted(usados)) if f]
    print(f"{len(usados)} emojis, {len(fallos)} fallos", *fallos, sep="\n")
