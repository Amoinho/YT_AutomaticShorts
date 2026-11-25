# -*- coding: utf-8 -*-
"""Voz con Edge-TTS (pronunciación, ritmo y tratamiento con FFmpeg) y sincronización exacta de los subtítulos."""

import logging
import asyncio
import inspect
import math
import os
import re

import edge_tts
import numpy as np
from moviepy import AudioFileClip

from bot.config import (
    AJUSTE_VELOCIDAD_FINAL, AJUSTE_VELOCIDAD_GANCHO, CADENA_VOZ, COLA_VOZ, COLA_VOZ_FINAL, FPS, TRATAR_VOZ,
    VELOCIDAD_TTS, VOZ_TTS,
)
from bot.utils import limpiar_texto, normalizar_texto

log = logging.getLogger(__name__)


FONETICA = {
    "Spider-Man": "Espáiderman", "Spiderman": "Espáiderman",
    "Iron Man": "Airon Man", "Wolverine": "Uólverin",
    "Doctor Doom": "Doctor Dum", "Deadpool": "Dédpul",
    "Batman": "Bátman", "Superman": "Súperman",
    "Joker": "Yóker", "Wonder Woman": "Uónder Uóman",
    "X-Men": "Eks Men", "Avengers": "Avényers",
    "Flash": "Flash", "Cyborg": "Sáiborg",
    "Justice League": "Yustis Lig", "Gotham": "Gótam",
    "Shazam": "Shazám", "Daredevil": "Dárdevil",
    "Punisher": "Púnisher", "Green Lantern": "Grin Lántern",
    "Nightwing": "Náituing", "Moon Knight": "Mun Náit",
    "Ghost Rider": "Goust Ráider", "Silver Surfer": "Sílver Súrfer",
    "Black Widow": "Blak Uídou", "Hawkeye": "Jókai",
    "Green Arrow": "Grin Árrou", "Deathstroke": "Déthstrouk",
    "Doomsday": "Dúmsdei", "Darkseid": "Dárksaid",
    "Knull": "Nul", "Onslaught": "Ónslot",
    "What If": "Uát If", "DCeased": "Disíst",
    # añadidos
    "Hulk": "Jalk", "She-Hulk": "Shi Jalk", "Doom": "Dum",
    "Black Panther": "Blak Pánter", "Doctor Strange": "Doctor Estréinch",
    "Scarlet Witch": "Escárlet Uích", "Star-Lord": "Estar Lord", "Groot": "Grut",
    "Rocket Raccoon": "Róket Racún", "Captain Marvel": "Cáptein Márvel",
    "Captain America": "Cáptein América", "Harley Quinn": "Járli Quin", "Red Hood": "Red Jud",
    "Green Goblin": "Grin Góblin", "Kraven": "Kréiven", "Juggernaut": "Yáguernot",
    "Sabretooth": "Séiber Tuz", "Brainiac": "Bréiniak", "Peacemaker": "Písmeiker",
    "Blue Beetle": "Blu Bítel", "Beast Boy": "Bist Bói", "Starfire": "Estárfaier",
    "Martian Manhunter": "Márshian Mánjanter", "Aquaman": "Ákuaman", "Nightcrawler": "Náitcroler",
    "Winter Soldier": "Uínter Sóulyer", "Quicksilver": "Cuíksilver", "Reverse-Flash": "Rivérs Flash",
    "Black Adam": "Blak Ádam", "Red Skull": "Red Escal", "Lex Luthor": "Lex Lúzor",
    "Two-Face": "Tu Féis", "Poison Ivy": "Póison Áivi", "Catwoman": "Cátuoman",
    "Batgirl": "Bátguerl", "Supergirl": "Súperguerl", "Carnage": "Cárnach",
    "Jean Grey": "Yin Grei", "Cyclops": "Sáiclops", "Mystique": "Mistík",
    "X-23": "Equis Veintitrés", "Miles Morales": "Máils Morales",
    "Human Torch": "Iúman Torch", "Mister Fantastic": "Míster Fantástic",
    "Batman Who Laughs": "Bátman Ju Laf", "Old Man Logan": "Old Man Lógan",
    "Injustice": "Inyástis", "Marvel Zombies": "Márvel Zombis", "Secret Wars": "Sícret Uors",
    "Civil War": "Sívil Uor", "Infinity Gauntlet": "Infíniti Góntlet", "Kingdom Come": "Kíngdom Cam",
    "Watchmen": "Uátchmen", "Mjolnir": "Miólnir", "Ra's al Ghul": "Ras al Gul",
    "Constantine": "Cónstantain", "Sentry": "Séntri", "Bane": "Béin",
    # videojuegos
    "Minecraft": "Máincraft", "Fortnite": "Fórtnait", "Roblox": "Róblox", "Master Chief": "Máster Chif",
    "Halo": "Jéilou", "The Last of Us": "De Last of As", "Five Nights at Freddy's": "Faiv Náits at Frédis",
    "Freddy": "Frédi", "Grand Theft Auto": "Grand Zeft Óto", "GTA": "Ge Te A", "Red Dead Redemption": "Red Ded Ridémpshon",
    "Call of Duty": "Col of Diúti", "Hollow Knight": "Jólou Náit", "Elden Ring": "Élden Ring",
    "Resident Evil": "Résident Ívil", "Silent Hill": "Sáilent Jil", "Pyramid Head": "Píramid Jed",
    "Doom Slayer": "Dum Sléier", "Doomguy": "Dum Gái", "Solid Snake": "Sólid Snéik", "Metal Gear": "Métal Guír",
    "Sonic": "Sónic", "Kirby": "Kérbi", "Donkey Kong": "Dónki Kong", "Crash Bandicoot": "Crash Bándicut",
    "Among Us": "Amóng As", "Cuphead": "Cápjed", "Undertale": "Ándertéil", "Dark Souls": "Dark Sóuls",
    "Cyberpunk": "Sáiberpank", "League of Legends": "Lig of Léyends", "Clash Royale": "Clash Roiál",
    "Street Fighter": "Estrít Fáiter", "Mortal Kombat": "Mórtal Kómbat", "Half-Life": "Jaf Láif",
    "GLaDOS": "Gládos", "BioShock": "Báioshok", "Assassin's Creed": "Asásins Crid", "Tomb Raider": "Tum Réider",
    "Final Fantasy": "Fáinal Fántasi", "God of War": "God of Uór", "The Witcher": "De Uícher",
    "Arkham": "Árkam", "PlayStation": "Pléisteishon", "Xbox": "Ex Box", "MissingNo": "Mísing No",
    "GTA V": "Ge Te A cinco", "GTA VI": "Ge Te A seis", "GTA 5": "Ge Te A cinco", "GTA 6": "Ge Te A seis",
    "Jumpman": "Yámpman", "Geralt": "Guéralt", "Ganondorf": "Gánondorf", "Sephiroth": "Séfirot",
}

_FONETICA_RE = [
    # limpiar_texto_para_voz quita los apóstrofes antes de aplicar esto: "Freddy's" llega como "Freddys"
    (re.compile(r"(?<!\w)" + re.escape(original.replace("'", "")) + r"(?!\w)", re.IGNORECASE), pron)
    for original, pron in sorted(FONETICA.items(), key=lambda kv: -len(kv[0]))
]


def limpiar_texto_para_voz(texto):
    texto_audio = limpiar_texto(texto).replace("*", "").replace("\u2026", "...")
    texto_audio = re.sub(r"\s*[;:\u2014\u2013]\s*", ", ", texto_audio)  # que sigan sonando como pausa
    texto_audio = re.sub(r"\d+[\uFE0F\u20E3]", "", texto_audio)
    texto_audio = re.sub(r"[^\w\s\.,!\?¿¡áéíóúÁÉÍÓÚñÑ\-]", "", texto_audio)
    texto_audio = re.sub(r"(?i)(curiosidad|número|numero|escena|punto)\s*\d+[\.:\-]*\s*", "", texto_audio)
    texto_audio = re.sub(r"^\s*\d+[\.\-\)]*\s*", "", texto_audio)
    for patron, pron in _FONETICA_RE:
        texto_audio = patron.sub(pron, texto_audio)
    return texto_audio.strip()


def velocidad_escena(i, total):
    v = VELOCIDAD_TTS + (AJUSTE_VELOCIDAD_GANCHO if i == 0 else AJUSTE_VELOCIDAD_FINAL if i == total - 1 else 0)
    return f"{v:+d}%"


def tratar_voz(ruta_audio):
    """Aplica CADENA_VOZ al mp3 en el sitio. Si FFmpeg falla, se queda la voz original."""
    if not TRATAR_VOZ:
        return
    try:
        import subprocess
        import imageio_ffmpeg
        tmp = ruta_audio + ".tratada.mp3"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-i", ruta_audio, "-af", CADENA_VOZ,
                        "-ar", "24000", "-b:a", "160k", tmp], check=True, timeout=60)
        os.replace(tmp, ruta_audio)
    except Exception as e:
        log.warning(f"No se pudo tratar la voz (se usa la original): {e}")


async def generar_voz_con_tiempos(texto_limpio_audio, ruta_audio, velocidad=None):
    sig = inspect.signature(edge_tts.Communicate.__init__)
    kwargs = {
        "text": texto_limpio_audio,
        "voice": VOZ_TTS,
        "rate": velocidad or f"{VELOCIDAD_TTS:+d}%",
        "pitch": "+0Hz",
        "volume": "+25%",
    }
    if "boundary" in sig.parameters:
        kwargs["boundary"] = "WordBoundary"

    for intento_voz in range(4):
        try:
            communicate = edge_tts.Communicate(**kwargs)
            audio_bytes = bytearray()
            marcas_palabras = []
            async for msg in communicate.stream():
                tipo = msg.get("type")
                if tipo == "audio":
                    audio_bytes.extend(msg["data"])
                elif tipo == "WordBoundary":
                    inicio_seg = msg.get("offset", 0) / 10_000_000.0
                    dur_seg = msg.get("duration", 0) / 10_000_000.0
                    marcas_palabras.append({"start": inicio_seg, "end": inicio_seg + dur_seg, "text": msg.get("text", "")})
            if not audio_bytes:
                raise RuntimeError("Audio vacío recibido de Edge-TTS.")
            with open(ruta_audio, "wb") as f:
                f.write(audio_bytes)
            tratar_voz(ruta_audio)
            return marcas_palabras
        except Exception:
            if intento_voz == 3:
                raise
            await asyncio.sleep(2 * (intento_voz + 1))
    return []


def cargar_voz(ruta_audio, marcas, ultima=False):
    """Carga la voz sin el silencio inicial (~0,1 s en cada escena) ni el final, y normaliza el volumen: las escenas
    quedan pegadas, sin aire muerto entre frase y frase. Las marcas de las palabras se desplazan lo mismo que se
    recorta (se modifican en la propia lista). Devuelve (audio, duración, segundo del mp3 donde empieza)."""
    audio = AudioFileClip(ruta_audio)
    dur_audio = audio.duration
    inicio = max(0.0, min(marcas[0]["start"] - 0.04, 0.4)) if marcas else 0.0
    if inicio > 0:
        for m in marcas:
            m["start"] = max(0.0, m["start"] - inicio)
            m["end"] = max(0.0, m["end"] - inicio)
    cola = COLA_VOZ_FINAL if ultima else COLA_VOZ
    fin = (inicio + marcas[-1]["end"] + cola) if marcas else (dur_audio - 0.12)
    fin = max(inicio + 0.8, min(dur_audio, fin))
    if inicio > 0 or fin < dur_audio - 0.02:
        audio = audio.subclipped(inicio, fin)
    try:
        pico = audio.max_volume(chunksize=2000)  # bloques pequeños: con el valor por defecto MoviePy falla al leer mp3
        if pico and pico > 0.01:
            audio = audio.with_volume_scaled(min(3.0, 0.85 / pico))
    except Exception:
        audio = audio.with_volume_scaled(1.3)
    return audio, fin - inicio, inicio


def envolvente_voz(ruta_audio, inicio, duracion):
    """Volumen de la voz en cada fotograma (0 = silencio, 1 = fuerte) para mover la boca de la mascota.
    Se decodifica el mp3 con el FFmpeg que trae MoviePy; si falla, la mascota se queda con la boca cerrada."""
    n = max(1, int(math.ceil(duracion * FPS)) + 1)
    try:
        import subprocess
        import imageio_ffmpeg
        crudo = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-ss", f"{inicio:.3f}",
                                "-t", f"{duracion:.3f}", "-i", ruta_audio, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                               check=True, capture_output=True, timeout=60).stdout
        muestras = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception as e:
        log.warning(f"No se pudo medir la voz para la mascota: {str(e)[:120]}")
        return np.zeros(n, dtype=np.float32)
    paso = 16000 // FPS
    muestras = np.pad(muestras, (0, max(0, n * paso - muestras.size)))[:n * paso]
    rms = np.sqrt(np.mean(muestras.reshape(n, paso) ** 2, axis=1))
    referencia = np.percentile(rms, 90) if np.any(rms > 1e-4) else 1.0
    return np.clip(rms / max(referencia, 1e-4), 0.0, 1.0).astype(np.float32)


def calcular_tiempos_subtitulos(chunks, marcas_palabras, duracion_total):
    n_chunks = len(chunks)
    if n_chunks == 0:
        return []
    if n_chunks == 1:
        return [(0.0, duracion_total)]

    if marcas_palabras:
        palabras_tts_norm = [normalizar_texto(m["text"]).replace(" ", "") for m in marcas_palabras]
        palabras_tts_norm = [p for p in palabras_tts_norm if p]

        if len(palabras_tts_norm) >= n_chunks:
            conteo_palabras_chunk = []
            for c in chunks:
                tokens_c = [normalizar_texto(w).replace(" ", "") for w in c.split()]
                tokens_c = [t for t in tokens_c if t]
                conteo_palabras_chunk.append(max(len(tokens_c), 1))

            total_tokens_chunks = sum(conteo_palabras_chunk)
            total_marcas = len(marcas_palabras)

            inicios = []
            cursor_palabra = 0
            for idx_c, num_w in enumerate(conteo_palabras_chunk):
                indice_marca = min(int(round((cursor_palabra / max(total_tokens_chunks, 1)) * total_marcas)), total_marcas - 1)
                primera_palabra_chunk = normalizar_texto(chunks[idx_c].split()[0]).replace(" ", "")
                if primera_palabra_chunk:
                    for despl in range(0, 3):
                        for signo in (1, -1):
                            cand = indice_marca + (despl * signo)
                            if 0 <= cand < total_marcas:
                                texto_marca = normalizar_texto(marcas_palabras[cand]["text"]).replace(" ", "")
                                if texto_marca and (texto_marca == primera_palabra_chunk or primera_palabra_chunk.startswith(texto_marca) or texto_marca.startswith(primera_palabra_chunk)):
                                    indice_marca = cand
                                    break
                        else:
                            continue
                        break
                t_inicio = min(marcas_palabras[indice_marca]["start"], max(0.0, duracion_total - 0.08))
                inicios.append(t_inicio)
                cursor_palabra += num_w

            inicios[0] = 0.0
            for k in range(1, n_chunks):
                if inicios[k] <= inicios[k - 1] + 0.06:
                    inicios[k] = min(inicios[k - 1] + 0.08, duracion_total - (n_chunks - k) * 0.05)

            tiempos_finales = []
            for k in range(n_chunks):
                t_ini = max(0.0, inicios[k])
                t_fin = inicios[k + 1] if k + 1 < n_chunks else duracion_total
                tiempos_finales.append((t_ini, max(0.06, t_fin - t_ini)))
            return tiempos_finales

    duracion_hablada = max(duracion_total - 0.08, duracion_total * 0.95)
    pesos = []
    for idx_c, c in enumerate(chunks):
        limpio = c.replace("*", "").strip()
        peso = max(len(re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", limpio)), 2)
        if idx_c < n_chunks - 1:
            if any(p in limpio for p in [".", "!", "?", ":", "…"]):
                peso += 6.0
            elif any(p in limpio for p in [",", ";", "—", "-"]):
                peso += 3.2
        pesos.append(peso)

    total_pesos = sum(pesos)
    tiempos_finales, t_actual = [], 0.0
    for k, p in enumerate(pesos):
        dur = max(0.08, duracion_total - t_actual) if k == n_chunks - 1 else duracion_hablada * (p / total_pesos)
        tiempos_finales.append((t_actual, dur))
        t_actual += dur
    return tiempos_finales
