"""Voz, efectos y música. Los efectos de juego se sintetizan aquí; los golpes y la música salen de assets/."""

import asyncio
import logging
import os
import wave
from functools import lru_cache

import numpy as np

from bot.config import DIR_MUSICA, DIR_SFX, rng
from bot.shorts.ajustes import VELOCIDAD_VOZ, VOZ
from bot.shorts.ffmpeg import ejecutar, leer_audio

log = logging.getLogger(__name__)

FREC = 44100
VOL_MUSICA, VOL_MUSICA_CON_VOZ = 0.11, 0.05
RMS_VOZ, RMS_MUSICA = 0.13, 0.12


# ---- Efectos ----
def _tono(frec, dur, caida, armonicos=(1.0,)):
    t = np.arange(int(dur * FREC)) / FREC
    onda = sum(a * np.sin(2 * np.pi * frec * (k + 1) * t) for k, a in enumerate(armonicos))
    return (onda * np.exp(-t * caida) * np.minimum(1, t * 400)).astype(np.float32)


def _sumar(partes):
    total = max(int(ini * FREC) + len(a) for ini, a in partes)
    salida = np.zeros(total, np.float32)
    for ini, a in partes:
        i = int(ini * FREC)
        salida[i:i + len(a)] += a
    return salida / max(1.0, np.abs(salida).max())


def _de_archivo(claves, dur, defecto):
    for nombre in sorted(os.listdir(DIR_SFX)) if os.path.isdir(DIR_SFX) else []:
        if any(c in nombre.lower() for c in claves):
            a = leer_audio(os.path.join(DIR_SFX, nombre), FREC)[:int(dur * FREC)]
            a = a / max(0.05, np.abs(a).max())
            fin = int(0.08 * FREC)
            a[-fin:] *= np.linspace(1, 0, len(a[-fin:]), dtype=np.float32)
            return a
    return defecto()


def _variante(nombre):
    """Uno de los sonidos de assets/sfx/<nombre>/ al azar, o None si no hay."""
    carpeta = os.path.join(DIR_SFX, nombre)
    archivos = sorted(os.listdir(carpeta)) if os.path.isdir(carpeta) else []
    if not archivos:
        return None
    maximo = {"tic": 0.15, "pop": 0.3, "barrido": 0.7}.get(nombre, 1.2)
    a = leer_audio(os.path.join(carpeta, rng.choice(archivos)), FREC)
    fuerte = np.flatnonzero(np.abs(a) > 0.02 * np.abs(a).max())
    a = a[fuerte[0]:][:int(maximo * FREC)] * (0.9 / np.abs(a).max())   # sin silencio delante: tiene que caer a tiempo
    fin = min(len(a), int(0.03 * FREC))
    a[-fin:] *= np.linspace(1, 0, fin, dtype=np.float32)
    return a


@lru_cache(maxsize=16)   # el mismo sonido durante todo el vídeo; cambia de un vídeo a otro
def efecto(nombre):
    if nombre in ("tic", "acierto", "pop", "barrido"):
        try:
            a = _variante(nombre)
            if a is not None:
                return a
        except Exception as e:
            log.warning(f"Efecto «{nombre}» sintetizado: {str(e)[:100]}")
    if nombre == "tic":
        return _tono(1250, 0.07, 60, (1, 0.4))
    if nombre == "acierto":
        return _sumar([(0, _tono(1046.5, 0.5, 7, (1, 0.35, 0.12))), (0.09, _tono(1568, 0.75, 6, (1, 0.35, 0.12)))])
    if nombre == "contador":
        return _sumar([(k * 0.045, _tono(700 + 45 * k, 0.04, 80, (1, 0.5))) for k in range(11)])
    if nombre == "pop":
        t = np.arange(int(0.1 * FREC)) / FREC
        return (np.sin(2 * np.pi * (380 * t + 3200 * t ** 2)) * np.exp(-t * 32)).astype(np.float32)
    if nombre == "barrido":
        return _de_archivo(("swoosh",), 0.7, lambda: efecto("pop"))
    if nombre == "golpe":
        return _de_archivo(("cinematic-hit", "bass-drop"), 1.4, lambda: _tono(70, 0.6, 7))
    raise KeyError(nombre)


# ---- Voz ----
async def _hablar(frase, ruta):
    import edge_tts
    for intento in range(4):
        try:
            await edge_tts.Communicate(frase, VOZ, rate=VELOCIDAD_VOZ).save(ruta)
            return
        except Exception:
            if intento == 3:
                raise
            await asyncio.sleep(2 * (intento + 1))


def voces(frases, carpeta):
    """{frase: audio} con los silencios recortados y todas al mismo volumen."""
    frases = list(dict.fromkeys(frases))
    rutas = [os.path.join(carpeta, f"voz_{i}.mp3") for i in range(len(frases))]

    async def todas():
        await asyncio.gather(*[_hablar(f, r) for f, r in zip(frases, rutas)])
    asyncio.run(todas())
    resultado = {}
    for frase, ruta in zip(frases, rutas):
        a = leer_audio(ruta, FREC)
        fuerte = np.flatnonzero(np.abs(a) > 0.02)
        if not len(fuerte):
            raise RuntimeError(f"voz vacía: {frase[:40]}")
        a = a[max(0, fuerte[0] - 800):fuerte[-1] + 2600]
        rms = np.sqrt(np.mean(a[np.abs(a) > 0.02] ** 2))
        resultado[frase] = np.tanh(a * (RMS_VOZ / rms) * 1.25).astype(np.float32)
    return resultado


# ---- Música y mezcla ----
def credito_musica(ruta):
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    if "kevin macleod" in nombre.lower():  # CC BY 4.0: la atribución es obligatoria
        return (f'🎵 "{nombre.split(" - ")[0]}" Kevin MacLeod (incompetech.com) · Licensed under Creative Commons: '
                f'By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/')
    return f"🎵 Música: {nombre}"


def _canciones(carpeta):
    if not os.path.isdir(carpeta):
        return []
    return [os.path.join(carpeta, n) for n in sorted(os.listdir(carpeta)) if n.lower().endswith((".mp3", ".wav", ".ogg"))]


def _musica(duracion, estilo):
    """Una canción de assets/musica/<estilo>/; si no hay, de las sueltas."""
    archivos = _canciones(os.path.join(DIR_MUSICA, estilo)) or _canciones(DIR_MUSICA)
    if not archivos:
        return None, None
    ruta = rng.choice(archivos)
    a = leer_audio(ruta, FREC)
    n = int(duracion * FREC)
    if len(a) > n + 30 * FREC:   # se saltan las introducciones suaves
        i = int(rng.uniform(12 * FREC, min(40 * FREC, len(a) - n)))
        a = a[i:]
    a = np.tile(a, n // len(a) + 1)[:n]
    a = a * (RMS_MUSICA / max(0.01, np.sqrt(np.mean(a ** 2))))
    return a.astype(np.float32), credito_musica(ruta)


def mezclar(escenas, audios_voz, ruta, estilo="listas"):
    """Escribe la pista completa en `ruta` (WAV). Devuelve el crédito de la música."""
    total = sum(e.duracion for e in escenas)
    n = int(total * FREC)
    voz, sfx = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def poner(pista, audio, segundo, volumen=1.0):
        i = int(segundo * FREC)
        trozo = audio[:max(0, n - i)]
        pista[i:i + len(trozo)] += trozo * volumen

    t = 0.0
    for e in escenas:
        for seg, frase in e.voces:
            poner(voz, audios_voz[frase], t + seg)
        for seg, nombre, volumen in e.sonidos():
            poner(sfx, efecto(nombre), t + seg, volumen)
        t += e.duracion
    mezcla = voz + sfx * 0.55
    musica, credito = _musica(total, estilo)
    if musica is not None:
        # la música baja cuando habla la voz
        bloque = FREC // 20
        activa = np.abs(np.pad(voz, (0, -n % bloque))).reshape(-1, bloque).max(axis=1) > 0.02
        activa = np.convolve(activa, np.ones(7) / 7, mode="same")
        curva = np.interp(np.arange(n), np.arange(len(activa)) * bloque, VOL_MUSICA + (VOL_MUSICA_CON_VOZ - VOL_MUSICA) * activa)
        mezcla += musica * (curva / RMS_MUSICA * 0.5)
    crudo = ruta + ".crudo.wav"
    with wave.open(crudo, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FREC)
        w.writeframes((np.tanh(mezcla) * 32000).astype(np.int16).tobytes())
    ejecutar("-i", crudo, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", FREC, "-ac", 2, ruta)
    os.remove(crudo)
    return credito
