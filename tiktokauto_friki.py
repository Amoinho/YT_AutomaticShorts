# -*- coding: utf-8 -*-
"""
CURIOSGEEKERAS · Bot de YouTube Shorts automáticos sobre cómics (Marvel y DC) y videojuegos

Flujo: elegir tema (aprendiendo de las visitas reales del canal) -> guion con Groq (1 llamada barata)
       -> voz (Edge-TTS) -> imágenes (Bing vía DDGS, IA de respaldo) -> montaje (MoviePy) -> YouTube
Montaje: karaoke, golpes en las palabras clave, onomatopeyas de cómic y la mascota del canal (mascota/*.png,
se dibuja con crear_mascota.py), que habla con la voz desde una burbuja arriba a la derecha.

Uso:
  python tiktokauto_friki.py                 Genera y publica un Short
  python tiktokauto_friki.py --no-subir      Genera el vídeo sin publicarlo (no toca el historial)
  python tiktokauto_friki.py --solo-guion    Solo genera el guion (cache/ultimo_guion.json)
  python tiktokauto_friki.py --guion F.json  Monta un guion ya generado (0 tokens)
  python tiktokauto_friki.py --stats         Actualiza y muestra qué personajes y formatos funcionan
  python tiktokauto_friki.py --tematica videojuegos   Fuerza la temática (comics o videojuegos) de este vídeo

Claves: van escritas en este archivo (GROQ_API_KEY, YOUTUBE_API_KEY) y el token de YouTube en token_youtube.pickle.
El repositorio es privado: no se usan los secrets de GitHub.
"""

import os
import re
import sys
import json
import math
import time
import random
import asyncio
import inspect
import hashlib
import argparse
import statistics
import urllib.parse
from datetime import datetime
from functools import lru_cache
from collections import defaultdict

import numpy as np
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    CompositeVideoClip,
    CompositeAudioClip,
    VideoClip,
    concatenate_videoclips,
    concatenate_audioclips,
    vfx,
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

GROQ_API_KEY = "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"
MODELO_GUION = os.getenv("MODELO_GUION", "openai/gpt-oss-120b")
# gpt-oss "piensa" antes de responder y esos tokens se cobran como salida.
# "low" basta para escribir un guion de 30 s y gasta muchísimo menos que el valor por defecto ("medium").
ESFUERZO_RAZONAMIENTO = os.getenv("ESFUERZO_RAZONAMIENTO", "low")
MAX_TOKENS_GUION = 3000
INTENTOS_GUION = 3   # intentos de guion por tema
INTENTOS_TEMA = 3    # temas que se prueban antes de rendirse (cabe de sobra en los 30 min del workflow)
# Verificación de hechos: 2.ª llamada corta (~2.000 tokens) que comprueba escena a escena que lo contado está en
# los datos de Wikipedia. Hace falta: sin historia real en los datos, gpt-oss se la inventa aunque se le prohíba
# (prueba del 7-nov-2026: "Iron Man se convirtió en una tostadora gigante", sin cifras ni nombres que lo delataran).
VERIFICAR_HECHOS = True
MAX_TOKENS_VERIFICACION = 1200

# Opcional: clave de la YouTube Data API para leer visitas aunque el token falle. Pégala aquí si la tienes.
YOUTUBE_API_KEY = ""
SCOPES_YOUTUBE = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # para leer visitas y aprender qué funciona
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # retención: qué % del vídeo ve la gente
]

NOMBRE_CANAL = "CuriosGeekeras"
# Súbela cada vez que cambie el montaje o el guion: se guarda en el historial y así --stats compara la retención
# de cada versión. v1 = vídeos antiguos; v2 = karaoke + golpes + más cortes + final en bucle;
# v3 = voz mexicana + mascota robot + onomatopeyas + corte con zoom + ganchos concretos + verificación de hechos;
# v4 = voz Giuseppe + mascota pingüino + series con número + horario de tarde-noche en Latinoamérica.
VERSION_MONTAJE = "v4"
# Voz multilingüe (lee el español con naturalidad y da las marcas de cada palabra para el karaoke). La eligió el
# usuario por sonar más natural. Habla más rápido que Álvaro: a +10 % lleva el mismo ritmo que los vídeos de antes.
# (El 94 % del público es de Latinoamérica: si se cambia, mejor una voz es-MX que una es-ES.)
VOZ_TTS = "it-IT-GiuseppeMultilingualNeural"
VELOCIDAD_TTS = 10          # % más rápido que la voz normal (ritmo de Short)
# Ritmo como una persona: el gancho entra con más energía y el final (pregunta) va algo más pausado
AJUSTE_VELOCIDAD_GANCHO, AJUSTE_VELOCIDAD_FINAL = +4, -5
# Tratamiento de la voz con FFmpeg (gratis, en local): ecualizador de locutor, menos 's' chillonas y compresión
# para que suene presente y constante como la de un YouTuber. No cambia la duración: el karaoke sigue cuadrando.
TRATAR_VOZ = True
CADENA_VOZ = ",".join([
    "highpass=f=75",                                         # fuera retumbes
    "equalizer=f=140:width_type=o:width=1.2:g=2.5",          # cuerpo, voz de locutor
    "equalizer=f=320:width_type=o:width=1:g=-2.5",           # quita el sonido 'de caja'
    "equalizer=f=3200:width_type=o:width=1.4:g=3",           # presencia: se entiende mejor en el móvil
    "equalizer=f=9000:width_type=o:width=1.5:g=1.5",         # aire
    "deesser=i=0.4",                                         # suaviza las 's'
    "acompressor=threshold=-26dB:ratio=4:attack=3:release=60:makeup=9dB:knee=4",
    "volume=6dB",
    "alimiter=limit=0.89:attack=2:release=50:level=disabled",
])

ANCHO, ALTO, FPS = 720, 1280, 30
FUENTE_W, FUENTE_H = 900, 1600      # imágenes guardadas algo más grandes: el zoom no pierde nitidez
TOTAL_ESCENAS = 6
MOSTRAR_ROTULO = True                # titular arriba solo al principio del vídeo (luego deja ver las imágenes)
DURACION_ROTULO, FUNDIDO_ROTULO = 3.5, 0.4   # segundos en pantalla y fundido de salida
# Final en bucle: tras la pregunta final se añade una coletilla que, al repetirse el Short, enlaza con el gancho
# ("...¿Tú qué harías? Y es que" → "Hulk se comió a Wolverine"). Groq no la escribía bien, por eso va en local.
BUCLE = True
PUENTES_BUCLE = ["Y es que", "Porque", "Y ojo, porque", "Y recuerda que"]
SEG_POR_IMAGEN = 1.8                 # una imagen nueva cada ~1,8 s (antes 2 por escena: 3-4 s cada una)
MAX_IMAGENES_ESCENA = 4
Y_ROTULO, ALTO_ROTULO = 95, 230
# Cambio de escena: corte seco con un zoom que vuelve rápido (antes la imagen entraba deslizando y dejaba ver
# negro). También en la primera imagen: el vídeo se mueve desde el fotograma 0, que es cuando la gente decide.
ZOOM_CORTE, DUR_ZOOM_CORTE = 0.14, 0.22
# Silencio que se deja tras la última palabra de cada escena (las escenas van pegadas, sin aire muerto)
COLA_VOZ, COLA_VOZ_FINAL = 0.12, 0.08

PROB_VIDEOJUEGOS = 0.35    # % de vídeos de videojuegos (el resto, cómics). Con datos, las visitas lo ajustan solas
MIN_VIDEOS_TEMATICA = 4    # vídeos con datos de cada temática antes de que las visitas muevan ese %
PROB_NICHO = 0.10          # personajes desconocidos (antes 25%: son los vídeos que menos visitas traen)
PROB_EXPLORACION = 0.15    # % de vídeos que ignoran las estadísticas para seguir probando cosas nuevas
PROB_SECUELA = 0.20        # prob. de hacer "Parte 2" cuando un vídeo reciente ha funcionado muy bien
COOLDOWN_PERSONAJE = 9     # vídeos que tienen que pasar antes de repetir protagonista (3 días)
HORAS_MIN_STATS = 36       # un vídeo más joven todavía no tiene visitas representativas
MIN_VIDEOS_STATS = 8       # mínimo de vídeos con datos antes de empezar a sesgar la elección
# Enganche = % de reproducciones que no deslizan en los primeros segundos (engagedViews / views de YouTube Analytics).
# En los 115 vídeos del canal es lo que más predice las visitas (correlación 0,49; el % visto no predice nada: 0,03):
# cada +0,10 de enganche trae x1,28 visitas. Por eso al aprender cuenta como log-visitas con esta pendiente.
PESO_ENGANCHE = 2.5

RUTA_LOG = "historial/historial_friki.txt"     # historial legible: fuente de verdad (se sube a git)
RUTA_ARCHIVO = "historial/historial_antiguo.txt"  # opcional: vídeos antiguos (solo lectura, para aprender)
RUTA_STATS = "historial/estadisticas.json"     # visitas por vídeo (si se borra, se vuelve a descargar)
RUTA_ULTIMO_GUION = "cache/ultimo_guion.json"

rng = random.SystemRandom()


# ============================================================
# PERSONAJES Y FORMATOS
# ============================================================

PESO_TIER = {"S": 6.0, "A": 2.5, "B": 1.0}
BOOST_TENDENCIA = 1.6

# nombre en inglés (es el que mejor encuentra imágenes) -> (universo, tier, nombre en español si cambia)
# Tier S = lo que más se busca · A = muy conocidos · B = conocidos. Las visitas reales ajustan esto solas.
PERSONAJES = {
    # ---------------- MARVEL ----------------
    "Spider-Man": ("Marvel", "S", None),
    "Deadpool": ("Marvel", "S", None),
    "Wolverine": ("Marvel", "S", None),
    "Venom": ("Marvel", "S", None),
    "Hulk": ("Marvel", "S", None),
    "Thanos": ("Marvel", "S", None),
    "Iron Man": ("Marvel", "S", None),
    "Doctor Doom": ("Marvel", "S", None),
    "Thor": ("Marvel", "S", None),
    "Loki": ("Marvel", "S", None),
    "Miles Morales": ("Marvel", "S", None),
    "Carnage": ("Marvel", "S", None),
    "Scarlet Witch": ("Marvel", "S", "Bruja Escarlata"),
    "Captain America": ("Marvel", "A", "Capitán América"),
    "Doctor Strange": ("Marvel", "A", None),
    "Ghost Rider": ("Marvel", "A", None),
    "Magneto": ("Marvel", "A", None),
    "Moon Knight": ("Marvel", "A", None),
    "Punisher": ("Marvel", "A", None),
    "Black Panther": ("Marvel", "A", None),
    "Green Goblin": ("Marvel", "A", "Duende Verde"),
    "Daredevil": ("Marvel", "A", None),
    "Galactus": ("Marvel", "A", None),
    "Silver Surfer": ("Marvel", "A", None),
    "Ultron": ("Marvel", "A", None),
    "Sentry": ("Marvel", "A", None),
    "Professor X": ("Marvel", "A", "Profesor X"),
    "Jean Grey": ("Marvel", "A", None),
    "Gambit": ("Marvel", "A", None),
    "Cyclops": ("Marvel", "A", "Cíclope"),
    "Juggernaut": ("Marvel", "A", None),
    "Kingpin": ("Marvel", "A", None),
    "Doctor Octopus": ("Marvel", "A", None),
    "Blade": ("Marvel", "A", None),
    "Apocalypse": ("Marvel", "A", "Apocalipsis"),
    "Mephisto": ("Marvel", "A", None),
    "Knull": ("Marvel", "A", None),
    "Storm": ("Marvel", "B", "Tormenta"),
    "Mystique": ("Marvel", "B", "Mística"),
    "Nightcrawler": ("Marvel", "B", "Rondador Nocturno"),
    "Mysterio": ("Marvel", "B", None),
    "Kraven the Hunter": ("Marvel", "B", "Kraven el Cazador"),
    "Spider-Gwen": ("Marvel", "B", None),
    "Kang the Conqueror": ("Marvel", "B", "Kang el Conquistador"),
    "Captain Marvel": ("Marvel", "B", "Capitana Marvel"),
    "Black Widow": ("Marvel", "B", "Viuda Negra"),
    "Hawkeye": ("Marvel", "B", "Ojo de Halcón"),
    "Vision": ("Marvel", "B", "Visión"),
    "Winter Soldier": ("Marvel", "B", "Soldado de Invierno"),
    "Ant-Man": ("Marvel", "B", None),
    "Star-Lord": ("Marvel", "B", None),
    "Groot": ("Marvel", "B", None),
    "Rocket Raccoon": ("Marvel", "B", None),
    "Namor": ("Marvel", "B", None),
    "Red Skull": ("Marvel", "B", "Cráneo Rojo"),
    "Sabretooth": ("Marvel", "B", "Dientes de Sable"),
    "X-23": ("Marvel", "B", None),
    "Cable": ("Marvel", "B", None),
    "The Thing": ("Marvel", "B", "La Mole"),  # así se llama en el doblaje latino (en España, "La Cosa")
    "Human Torch": ("Marvel", "B", "Antorcha Humana"),
    "Mister Fantastic": ("Marvel", "B", "Míster Fantástico"),
    "Quicksilver": ("Marvel", "B", "Mercurio"),
    "Rogue": ("Marvel", "B", "Pícara"),
    "Colossus": ("Marvel", "B", "Coloso"),
    "Nebula": ("Marvel", "B", None),
    "Gamora": ("Marvel", "B", None),
    "Drax": ("Marvel", "B", None),
    "Falcon": ("Marvel", "B", "Halcón"),
    "Shang-Chi": ("Marvel", "B", None),
    "Hela": ("Marvel", "B", None),
    "She-Hulk": ("Marvel", "B", None),
    # ---------------- DC ----------------
    "Batman": ("DC", "S", None),
    "Joker": ("DC", "S", None),
    "Superman": ("DC", "S", None),
    "Darkseid": ("DC", "S", None),
    "The Flash": ("DC", "A", "Flash"),
    "Wonder Woman": ("DC", "A", None),
    "Harley Quinn": ("DC", "A", None),
    "Nightwing": ("DC", "A", None),
    "Red Hood": ("DC", "A", None),
    "Lex Luthor": ("DC", "A", None),
    "Bane": ("DC", "A", None),
    "Black Adam": ("DC", "A", None),
    "Green Lantern": ("DC", "A", "Linterna Verde"),
    "Reverse-Flash": ("DC", "A", "Flash Reverso"),
    "Doomsday": ("DC", "A", None),
    "Deathstroke": ("DC", "A", None),
    "Lobo": ("DC", "A", None),
    "Batman Who Laughs": ("DC", "A", "Batman que Ríe"),
    "Shazam": ("DC", "B", None),
    "Aquaman": ("DC", "B", None),
    "Constantine": ("DC", "B", None),
    "Two-Face": ("DC", "B", "Dos Caras"),
    "Riddler": ("DC", "B", "Acertijo"),
    "Penguin": ("DC", "B", "Pingüino"),
    "Scarecrow": ("DC", "B", "Espantapájaros"),
    "Poison Ivy": ("DC", "B", "Hiedra Venenosa"),
    "Catwoman": ("DC", "B", None),
    "Robin": ("DC", "B", None),
    "Supergirl": ("DC", "B", None),
    "Martian Manhunter": ("DC", "B", "Detective Marciano"),
    "Brainiac": ("DC", "B", None),
    "Sinestro": ("DC", "B", None),
    "Raven": ("DC", "B", None),
    "Starfire": ("DC", "B", None),
    "Cyborg": ("DC", "B", None),
    "Peacemaker": ("DC", "B", None),
    "Green Arrow": ("DC", "B", "Flecha Verde"),
    "Zatanna": ("DC", "B", None),
    "Doctor Fate": ("DC", "B", None),
    "Bizarro": ("DC", "B", None),
    "Ra's al Ghul": ("DC", "B", None),
    "Blue Beetle": ("DC", "B", None),
    "Beast Boy": ("DC", "B", None),
    "Mr. Freeze": ("DC", "B", None),
    "Clayface": ("DC", "B", None),
    "Swamp Thing": ("DC", "B", "La Cosa del Pantano"),
}

# Personajes con estreno o tráiler reciente: reciben un empujón extra.
# ACTUALIZA esta lista cada mes con lo que esté de moda (tráileres, estrenos, series).
TENDENCIA = {
    "Doctor Doom", "Thor", "Loki", "Captain America", "Magneto", "Professor X", "Cyclops",
    "Gambit", "Mystique", "Nightcrawler", "The Thing", "Human Torch", "Mister Fantastic",
    "Spider-Man", "Punisher", "Hulk", "Supergirl", "Lobo", "Clayface", "Green Lantern",
}

# Personajes "de culto" para el formato de nicho: poco conocidos pero con poderes o historias alucinantes,
# y con artículo en Wikipedia (así el guion se basa en hechos reales). Se usan una sola vez cada uno.
NICHO = {
    "Squirrel Girl": "Marvel", "Doop": "Marvel", "Madcap": "Marvel", "Mojo": "Marvel",
    "Ego the Living Planet": "Marvel", "Fin Fang Foom": "Marvel", "Man-Thing": "Marvel",
    "Howard the Duck": "Marvel", "Gwenpool": "Marvel", "Black Bolt": "Marvel", "Beyonder": "Marvel",
    "Molecule Man": "Marvel", "Living Tribunal": "Marvel", "Franklin Richards": "Marvel", "Legion": "Marvel",
    "Mister Sinister": "Marvel", "Shuma-Gorath": "Marvel", "Dormammu": "Marvel",
    "Taskmaster": "Marvel", "Bullseye": "Marvel", "Omega Red": "Marvel", "Mister Immortal": "Marvel",
    "Annihilus": "Marvel", "Gorr the God Butcher": "Marvel", "Adam Warlock": "Marvel", "Arcade": "Marvel",
    "Deathlok": "Marvel", "Morbius": "Marvel", "Emma Frost": "Marvel", "Proteus": "Marvel",
    "Nightmare": "Marvel", "Sleepwalker": "Marvel", "Unus the Untouchable": "Marvel", "Arnim Zola": "Marvel",
    "MODOK": "Marvel", "Bob, Agent of Hydra": "Marvel", "Rhino": "Marvel", "Sandman": "Marvel",
    "Doctor Manhattan": "DC", "Plastic Man": "DC", "Metamorpho": "DC", "The Spectre": "DC",
    "Phantom Stranger": "DC", "Etrigan the Demon": "DC", "Ambush Bug": "DC", "Mister Mxyzptlk": "DC",
    "Amazo": "DC", "Anti-Monitor": "DC", "Booster Gold": "DC", "Detective Chimp": "DC",
    "Gorilla Grodd": "DC", "Killer Croc": "DC", "Solomon Grundy": "DC", "Kite Man": "DC",
    "Matter-Eater Lad": "DC", "Mister Miracle": "DC", "Kilowog": "DC",
    "Larfleeze": "DC", "Starro": "DC", "Despero": "DC", "Mongul": "DC", "Black Manta": "DC",
    "Deadman": "DC", "Vandal Savage": "DC", "Man-Bat": "DC", "Bat-Mite": "DC", "Krypto": "DC",
    "Ragman": "DC", "Gentleman Ghost": "DC", "Atrocitus": "DC", "Parallax": "DC", "Chemo": "DC",
    "Calendar Man": "DC", "Professor Pyg": "DC",
}

# ============================================================
# VIDEOJUEGOS
# ============================================================
# tema (nombre que mejor encuentra imágenes) -> (franquicia, tier, nombre en español si cambia,
#                                              artículo de Wikipedia, ¿tiene historia/lore?)
# Todos los artículos se comprobaron en Wikipedia el 2026-11-06. El último campo es "tiene una historia OSCURA
# documentada": si es False no se hace el formato de lore (con Kirby o Bowser la IA se inventaba la historia).
JUEGOS = {
    # ---- tier S: lo que más se busca ----
    "Minecraft": ("Minecraft", "S", None, "Minecraft", False),
    "GTA San Andreas": ("Grand Theft Auto", "S", None, "Grand Theft Auto: San Andreas", True),
    "GTA V": ("Grand Theft Auto", "S", "GTA 5", "Grand Theft Auto V", True),
    "GTA VI": ("Grand Theft Auto", "S", "GTA 6", "Grand Theft Auto VI", True),
    "Mario": ("Super Mario", "S", None, "Mario", False),
    "Kratos": ("God of War", "S", None, "Kratos (God of War)", True),
    "Five Nights at Freddy's": ("Five Nights at Freddy's", "S", None, "Five Nights at Freddy's", True),
    "Pokémon": ("Pokémon", "S", None, "Pokémon (video game series)", False),
    # ---- tier A ----
    "Link": ("The Legend of Zelda", "A", None, "Link (The Legend of Zelda)", False),
    "Sonic": ("Sonic the Hedgehog", "A", None, "Sonic the Hedgehog (character)", False),
    "Pikachu": ("Pokémon", "A", None, "Pikachu", False),
    "Fortnite": ("Fortnite", "A", None, "Fortnite Battle Royale", False),
    "Roblox": ("Roblox", "A", None, "Roblox", False),
    "Elden Ring": ("Elden Ring", "A", None, "Elden Ring", True),
    "Red Dead Redemption 2": ("Red Dead Redemption", "A", None, "Red Dead Redemption 2", True),
    "The Last of Us": ("The Last of Us", "A", None, "The Last of Us", True),
    "Geralt of Rivia": ("The Witcher", "A", "Geralt de Rivia", "Geralt of Rivia", True),
    "Master Chief": ("Halo", "A", None, "Master Chief (Halo)", True),
    "Leon S. Kennedy": ("Resident Evil", "A", "Leon Kennedy", "Leon S. Kennedy", True),
    "Call of Duty": ("Call of Duty", "A", None, "Call of Duty", False),
    "Hollow Knight": ("Hollow Knight", "A", None, "Hollow Knight", True),
    "Batman: Arkham Asylum": ("Batman: Arkham", "A", None, "Batman: Arkham Asylum", True),
    # ---- tier B ----
    "Ellie": ("The Last of Us", "B", None, "Ellie (The Last of Us)", True),
    "Arthur Morgan": ("Red Dead Redemption", "B", None, "Arthur Morgan", True),
    "Bowser": ("Super Mario", "B", None, "Bowser (character)", False),
    "Luigi": ("Super Mario", "B", None, "Luigi (character)", False),
    "Ganon": ("The Legend of Zelda", "B", "Ganondorf", "Ganon", False),
    "Samus Aran": ("Metroid", "B", None, "Samus Aran", False),
    "Donkey Kong": ("Donkey Kong", "B", None, "Donkey Kong (character)", False),
    "Kirby": ("Kirby", "B", None, "Kirby (character)", False),
    "Mewtwo": ("Pokémon", "B", None, "Mewtwo", True),
    "MissingNo.": ("Pokémon", "B", None, "MissingNo.", False),
    "Solid Snake": ("Metal Gear", "B", None, "Solid Snake", True),
    "Lara Croft": ("Tomb Raider", "B", None, "Lara Croft", True),
    "Nemesis": ("Resident Evil", "B", None, "Nemesis (Resident Evil)", True),
    "Pyramid Head": ("Silent Hill", "B", None, "Pyramid Head", True),
    "Cloud Strife": ("Final Fantasy", "B", None, "Cloud Strife", True),
    "Sephiroth": ("Final Fantasy", "B", None, "Sephiroth (Final Fantasy)", True),
    "Ezio Auditore": ("Assassin's Creed", "B", None, "Ezio Auditore da Firenze", True),
    "Doom": ("Doom", "B", None, "Doom (1993 video game)", False),
    "Doom Slayer": ("Doom", "B", None, "Doomguy", True),
    "GLaDOS": ("Portal", "B", None, "GLaDOS", True),
    "Half-Life 2": ("Half-Life", "B", None, "Half-Life 2", True),
    "Crash Bandicoot": ("Crash Bandicoot", "B", None, "Crash Bandicoot (character)", False),
    "Pac-Man": ("Pac-Man", "B", None, "Pac-Man", False),
    "Tetris": ("Tetris", "B", None, "Tetris", False),
    "Undertale": ("Undertale", "B", None, "Undertale", True),
    "Cuphead": ("Cuphead", "B", None, "Cuphead", False),
    "Dark Souls": ("Dark Souls", "B", None, "Dark Souls (video game)", True),
    "Cyberpunk 2077": ("Cyberpunk", "B", None, "Cyberpunk 2077", True),
    "Among Us": ("Among Us", "B", None, "Among Us", False),
    "Silent Hill 2": ("Silent Hill", "B", None, "Silent Hill 2", True),
    "BioShock": ("BioShock", "B", None, "BioShock", True),
    "Metal Gear Solid": ("Metal Gear", "B", None, "Metal Gear Solid (video game)", True),
    "Street Fighter II": ("Street Fighter", "B", None, "Street Fighter II", False),
    "Mortal Kombat": ("Mortal Kombat", "B", None, "Mortal Kombat (1992 video game)", True),
    "League of Legends": ("League of Legends", "B", None, "League of Legends", False),
    "Clash Royale": ("Clash Royale", "B", None, "Clash Royale", False),
}

# Juegos con estreno o noticia reciente: empujón extra. ACTUALIZA esta lista cada mes.
TENDENCIA_JUEGOS = {"GTA VI"}

FORMATOS_JUEGOS = {
    "vj_curiosidades": {
        "peso": 3.0,
        "nombre": "Datos que no sabías",
        "guia": "Curiosidades REALES y concretas de {p}. 1: la más impactante. 2-5: un dato nuevo por escena, "
                "de lo raro a lo más loco. 6: remate + pregunta.",
    },
    "vj_secretos": {
        "peso": 3.0,
        "nombre": "Secretos que casi nadie encontró",
        "guia": "Detalles, secretos o mecánicas REALES de {p} que la mayoría de jugadores no conoce. "
                "1: el secreto más loco. 2: dónde está o cómo se descubrió. 3-4: otros detalles concretos. "
                "5: el más sorprendente. 6: remate + pregunta.",
    },
    "vj_desarrollo": {
        "peso": 2.5,
        "nombre": "Cómo se creó (y lo que casi sale distinto)",
        "guia": "La historia REAL de cómo se creó {p}. 1: el dato de desarrollo más sorprendente. 2: lo más raro "
                "de cómo iba a ser al principio. 3: quién lo creó y cuándo. 4: qué cambió y por qué. 5: el problema "
                "o la decisión que lo cambió todo. 6: resultado + pregunta.",
    },
    "vj_lore": {
        "peso": 2.5,
        "solo_con_historia": True,
        "nombre": "Su historia más oscura",
        "guia": "El momento o la historia más oscura o trágica del lore OFICIAL de {p}. 1: gancho con lo más duro. "
                "2: un detalle todavía peor. 3: contexto. 4: qué pasó. 5: la consecuencia. 6: remate + pregunta.",
    },
    "vj_record": {
        "peso": 1.5,
        "nombre": "Cifras y récords que parecen imposibles",
        "guia": "Números REALES de {p} (ventas, récords, premios, presupuesto, jugadores) que suenan imposibles. "
                "Usa solo cifras que aparezcan en los DATOS. 1: la cifra más bestia. 2-5: una cifra o récord nuevo "
                "por escena, con su contexto. 6: remate + pregunta.",
    },
    "vj_polemica": {
        "peso": 1.5,
        "nombre": "La polémica que casi lo hunde",
        "guia": "Una polémica, demanda, censura o problema legal REAL de {p}. 1: la polémica concreta en una frase. "
                "2: lo más grave. 3: qué pasó. 4: cómo reaccionó la gente. 5: cómo acabó. 6: opinión + pregunta.",
    },
}

# Secciones de Wikipedia que alimentan cada formato de videojuegos
SECCIONES_JUEGOS = {
    "vj_curiosidades": ("development", "concept", "conception", "creation", "design", "voice", "localization",
                        "legacy", "cultural impact", "release", "origin", "history"),
    "vj_secretos": ("gameplay", "design", "secret", "easter egg", "glitch", "hidden", "modification", "game modes"),
    "vj_desarrollo": ("development", "concept", "conception", "creation", "design", "production", "origin", "history"),
    "vj_lore": ("plot", "synopsis", "premise", "story", "role in", "backstory", "fictional", "biography",
                "characterization", "setting", "appearances", "common elements"),
    "vj_record": ("sales", "reception", "accolades", "awards", "legacy", "industry impact", "esports",
                  "competitive", "critical response", "commercial"),
    "vj_polemica": ("controvers", "legal", "lawsuit", "censorship", "criticism", "negotiations"),
}
# En los juegos la recepción (ventas, premios) sí interesa
SECCIONES_IGNORADAS_JUEGOS = ("see also", "references", "external links", "notes", "further reading",
                              "bibliography", "footnotes", "citations",
                              # cameos, merchandising y adaptaciones: listas sin historia que contar
                              "other appearances", "outside", "merchandise", "promotion", "in other media",
                              "other media", "film adaptation", "television", "spin-off", "other games", "cameo",
                              "crossover")
PALABRAS_CIFRAS = ("million", "billion", "copies", "record", "best-selling", "highest", "fastest", "sold")

PROMPT_SISTEMA_JUEGOS = """Eres guionista de YouTube Shorts virales en español sobre videojuegos (personajes, sagas, secretos y desarrollo). Tus guiones duran 25-35 segundos, se entienden a la primera y la gente los ve hasta el final.

ESTRUCTURA: 6 escenas que cuentan UNA sola historia continua; cada escena sigue a la anterior (causa → consecuencia).
- Escena 1 (gancho, 7-12 palabras): nombra el juego o personaje y suelta el hecho más impactante y concreto de toda la historia. Tiene que provocar un "¿qué?" y entenderse al instante. Ej.: "Mario no se llamaba Mario: al principio era Jumpman." Prohibido empezar con "¿Sabías que", "Descubre", "Conoce", "Imagina", "Hoy", "En este video", "Hola" o "Te cuento", y prohibidas las promesas vagas ("el secreto que oculta", "lo que nadie sabe", "deja a todos sin aliento", "nadie lo vio venir").
- Escena 2 (12-18 palabras): no frenes con contexto: sigue con el siguiente hecho más fuerte de los DATOS o abre una duda ("Pero lo más loco es que…"). El contexto (quién, cuándo) va en las escenas 3-4.
- Escenas 3-5 (12-18 palabras): cada una aporta un dato nuevo y concreto (quién, en qué juego, cuándo, qué pasó, por qué). Cero relleno. Guarda lo más fuerte para la escena 5.
- Escena 6 (9-14 palabras): remate breve + una pregunta que se conteste con una palabra, eligiendo entre dos opciones concretas. Ej.: "¿Mario o Sonic?", "¿Lo sabías: sí o no?".

ESTILO:
- Español latino neutro (casi todo el público es de México y Latinoamérica), coloquial, frases cortas, como si se lo contaras a un amigo gamer. Nada de "vosotros" ni de palabras de España ("vale", "tío", "mola", "flipar", "guay", "pillar") y nunca "coger".
- Conectores naturales: "pero", "el problema es que", "y lo peor", "así que", "por eso".
- Prohibido: "cabe mencionar", "fascinante", "icónico", "épico", "sin lugar a dudas", "demostrando así", "en resumen", emojis y numeraciones.
- Todos los datos tienen que ser VERDADEROS y comprobables en los juegos oficiales o en su desarrollo documentado: no inventes secretos, trucos, cifras, fechas ni escenas. Si dudas de un dato, no lo uses. Cita juegos, años, ventas o nombres de creadores solo si aparecen en los DATOS que te paso, y copia los nombres de personas tal cual vienen. Escribe las cifras siempre con dígitos, no con letras.
- Ortografía perfecta en español. Los nombres de juegos y personajes van en su forma oficial.
- En cada escena marca 1-2 palabras clave con asteriscos: *PALABRA* (una sola palabra por par de asteriscos).

IMÁGENES: por escena, 3 búsquedas DISTINTAS para Bing Images en inglés (3-6 palabras) que muestren exactamente lo narrado, en el orden en que se cuenta, con el nombre oficial del juego o personaje. Ej.: "Kratos Blades of Chaos God of War".

METADATOS:
- fuente: el juego REAL (título y año) en el que se basa todo. Es lo primero que decides; cuenta solo lo que pasa ahí o en su desarrollo.
- titulo_youtube: máx. 60 caracteres, concreto e intrigante, con el nombre del juego o personaje; sin asteriscos y sin copiar el nombre del formato. Ej.: "Por qué Mario se llamaba Jumpman".
- titulo_pantalla: rótulo fijo del vídeo, 3-6 palabras en MAYÚSCULAS que resuman el gancho. Ej.: "MARIO NO SE LLAMABA MARIO".
- descripcion_youtube: 1-2 frases con palabras clave que la gente busca.
- resumen: máx. 20 palabras con los hechos concretos que cuentas.
- personaje: nombre oficial del personaje o juego. universo: "Videojuegos"."""

EXTRA_ALIAS = {
    "flash": "The Flash", "kraven": "Kraven the Hunter", "kang": "Kang the Conqueror",
    "rocket": "Rocket Raccoon", "hombre arana": "Spider-Man", "the punisher": "Punisher",
    "castigador": "Punisher", "el castigador": "Punisher", "doctor muerte": "Doctor Doom",
    "dr doom": "Doctor Doom", "the joker": "Joker", "guason": "Joker", "the hulk": "Hulk",
    "mister freeze": "Mr. Freeze", "the riddler": "Riddler", "the penguin": "Penguin",
    "the sentry": "Sentry", "capitan america": "Captain America", "x 23": "X-23", "la cosa": "The Thing",
}

# Pesos revisados con los 115 vídeos del canal (nov. 2026): "¿qué pasaría si...?" es lo que más gente retiene en el
# primer segundo (51 %) y más visitas saca; los duelos y los personajes de nicho también enganchan (50 %);
# curiosidades y tragedias son lo que más se desliza (43 %). Las visitas reales siguen ajustándolos solas.
# En todas las guías la escena 2 sube la apuesta: el contexto ("qué lo provocó") va después, no justo tras el gancho.
FORMATOS = {
    "what_if": {
        "peso": 3.5,
        "nombre": "¿Qué pasaría si...? (universo alternativo)",
        "guia": "Un universo alternativo REAL (What If, Elseworlds, Marvel Zombies, DCeased, Injustice, "
                "Old Man Logan, Kingdom Come...) donde {p} cambia, se corrompe o pierde el control. "
                "1: la premisa más impactante. 2: lo primero (y más bestia) que hizo. 3: qué lo provocó. "
                "4: quién intentó pararlo y por qué falló. 5: el momento más brutal. 6: cómo acabó + pregunta.",
    },
    "pelea_real": {
        "peso": 3.0,
        "nombre": "Su pelea real más brutal",
        "guia": "El combate más brutal que {p} tuvo DE VERDAD en un cómic oficial contra un rival conocido; si te paso "
                "DATOS, elige un combate que aparezca en ellos. 1: quién contra quién y lo más bestia que pasó. "
                "2: un momento del combate aún más salvaje. 3: por qué se pelearon. 4: el giro del combate. "
                "5: quién ganó y cómo. 6: consecuencia + \"¿Quién gana la revancha?\".",
    },
    "versus": {
        "peso": 2.5,
        "nombre": "Duelo a muerte",
        "guia": "Análisis de un duelo hipotético {p} contra {rival}: escríbelo en condicional (ganaría, podría) y "
                "apoya cada argumento en una habilidad o hazaña REAL de los DATOS; no narres una pelea inventada "
                "como si hubiera pasado. 1: el choque y por qué está tan igualado. 2: quién tendría ventaja al "
                "principio y por qué. 3: cómo chocarían sus poderes concretos. 4: la carta oculta (real) que lo "
                "cambiaría todo. 5: quién ganaría y por qué. 6: veredicto + \"¿{p} o {rival}?\".",
    },
    "oscuro": {
        "peso": 2.5,
        "nombre": "Su historia más oscura",
        "guia": "UNA historia real y perturbadora de {p} en un cómic oficial. 1: lo más impactante. "
                "2: un detalle todavía más perturbador. 3: cómo empezó y quién lo causó. "
                "4: lo más extremo que tuvo que hacer. 5: cómo terminó. 6: la consecuencia final + pregunta.",
    },
    "version_rota": {
        "peso": 2.0,
        "nombre": "Su versión más rota",
        "guia": "La versión alternativa más poderosa o retorcida de {p}, con su nombre real. "
                "1: por qué es la más temida. 2: su peor hazaña o atrocidad. 3: qué la creó. "
                "4: sus nuevos poderes. 5: cómo la pararon (o si nadie pudo). 6: remate + pregunta.",
    },
    "curiosidades": {
        "peso": 2.0,
        "nombre": "Datos que casi nadie sabe",
        "guia": "3 datos reales y poco conocidos de {p} (cómics, películas, su creación o easter eggs). "
                "1: el dato más loco, contado ya en una frase concreta (no lo prometas: cuéntalo). "
                "2-3: otro dato sorprendente bien explicado. 4-5: el dato con más historia detrás. "
                "6: un último dato rápido + pregunta.",
    },
    "tragedia": {
        "peso": 1.5,
        "nombre": "Su peor día",
        "guia": "La peor traición o tragedia real que sufrió {p} en los cómics. 1: la traición o tragedia concreta "
                "en una frase (quién le hizo qué). 2: el detalle más cruel. 3: contexto (quién y por qué confiaba). "
                "4: su reacción. 5: cómo se vengó o cómo le cambió. 6: reflexión + pregunta.",
    },
    "debilidad": {
        "peso": 2.0,
        "nombre": "Su debilidad más absurda o peligrosa",
        "guia": "La debilidad, límite o derrota más sorprendente de {p} que sea canon. 1: la debilidad concreta, "
                "dicha sin rodeos. 2: la vez que casi acaba con su vida. 3: de dónde viene. 4: cómo funciona. "
                "5: quién la explotó mejor. 6: remate + pregunta.",
    },
    "poder_oculto": {
        "peso": 2.0,
        "nombre": "El poder que nadie recuerda",
        "guia": "Un poder, habilidad o hazaña real de {p} que casi nadie conoce y que lo hace mucho más "
                "peligroso. 1: el poder concreto, dicho sin rodeos. 2: la vez que lo usó al máximo. "
                "3: cuándo apareció. 4: cómo funciona. 5: por qué no lo usa siempre. 6: remate + pregunta.",
    },
    "absurdo": {
        "peso": 1.0,  # sin historia absurda en los DATOS, la IA se la inventa (Iron Man "tostadora"): poco peso
        "nombre": "Momento absurdo pero canon",
        "guia": "Una historia ridícula o surrealista que le pasó de verdad a {p} en un cómic oficial y que aparezca en "
                "los DATOS; si no traen ninguna, cuenta el hecho más raro que sí aparezca. 1: lo más absurdo. "
                "2: otro detalle ridículo de esa historia. 3: cómo llegó a esa situación. 4: qué pasó exactamente. "
                "5: cómo terminó. 6: remate + pregunta.",
    },
}

FORMATO_NICHO = {
    "nombre": "Personaje de culto con poderes alucinantes",
    # El orden original (origen en la escena 2) funciona: estos ganchos retienen al 50-56 %, y pedir aquí "su hazaña
    # más bestia" hacía que la IA se inventara peleas que no salen en los datos (pruebas del 7-nov-2026)
    "guia": "Preséntalo desde cero a alguien que no lo conoce. 1: \"Este es {p}, el [héroe/villano] de [Marvel/DC] "
            "capaz de [su poder o hazaña más loca]\". 2: origen y primera aparición. 3: cómo funcionan sus poderes. "
            "4: su hazaña más bestia que aparezca en los DATOS. 5: dato curioso o debilidad. "
            "6: \"¿Merece su propia película: sí o no?\".",
}

# Series con número ("¿Quién gana? #12"): crean hábito y la gente se suscribe para no perderse el siguiente.
# Cada formato pertenece a una serie; el número sale del historial (el mayor EPISODIO de esa serie + 1) y va en el
# título, en una insignia en pantalla y en la descripción.
SERIES = True
SERIE_DE_FORMATO = {
    "versus": "¿Quién gana?", "pelea_real": "¿Quién gana?",
    "what_if": "¿Qué pasaría si...?",
    "oscuro": "Cómics oscuros", "tragedia": "Cómics oscuros", "version_rota": "Cómics oscuros",
    "curiosidades": "Datos que nadie sabe", "poder_oculto": "Datos que nadie sabe",
    "debilidad": "Datos que nadie sabe", "absurdo": "Datos que nadie sabe",
    "nicho": "Personajes olvidados",
    "vj_curiosidades": "Secretos gamer", "vj_secretos": "Secretos gamer", "vj_desarrollo": "Secretos gamer",
    "vj_lore": "Secretos gamer", "vj_record": "Secretos gamer", "vj_polemica": "Secretos gamer",
}

# Sección de Wikipedia que mejor alimenta cada formato
SECCIONES_FORMATO = {
    "what_if": ("alternative versions", "alternate versions", "other versions"),
    "version_rota": ("alternative versions", "alternate versions", "other versions"),
    "poder_oculto": ("powers and abilities", "abilities", "powers"),
    "debilidad": ("powers and abilities", "weakness", "abilities"),
    "versus": ("powers and abilities", "abilities", "powers"),
    "curiosidades": ("publication history", "creation", "development", "concept", "legacy", "cultural impact"),
    "oscuro": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "tragedia": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "pelea_real": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "absurdo": ("fictional character biography", "publication history", "biography"),
    "nicho": ("powers and abilities", "fictional character biography", "publication history", "biography"),
}

# Instrucciones fijas (van en el mensaje de sistema). Cortas a propósito: cada palabra se paga en cada vídeo.
PROMPT_SISTEMA = """Eres guionista de YouTube Shorts virales en español sobre cómics de Marvel y DC. Tus guiones duran 25-35 segundos, se entienden a la primera y la gente los ve hasta el final.

ESTRUCTURA: 6 escenas que cuentan UNA sola historia continua; cada escena sigue a la anterior (causa → consecuencia).
- Escena 1 (gancho, 7-12 palabras): nombra al personaje y suelta el hecho más impactante y concreto de toda la historia. Tiene que provocar un "¿qué?" y entenderse al instante; funciona mejor un choque entre dos nombres conocidos o una imagen imposible. Ej.: "Hulk se comió a Wolverine… y Logan salió cortándole el estómago." Prohibido empezar con "¿Sabías que", "Descubre", "Conoce", "Imagina", "Hoy", "En este video", "Hola" o "Te cuento", y prohibidas las promesas vagas ("el secreto que oculta", "lo que nadie sabe", "deja a todos sin aliento", "nadie lo vio venir").
- Escena 2 (12-18 palabras): no frenes con contexto: sigue con el siguiente hecho más fuerte de los DATOS o abre una duda ("Pero lo peor es que…"). El contexto (quién, cuándo, por qué) va en las escenas 3-4.
- Escenas 3-5 (12-18 palabras): cada una aporta un dato nuevo y concreto (quién, en qué cómic, qué hizo, por qué). Cero relleno. Guarda lo más fuerte para la escena 5.
- Escena 6 (9-14 palabras): remate breve + una pregunta que se conteste con una palabra, eligiendo entre dos opciones concretas. Ej.: "¿Hulk o Wolverine?", "¿Lo perdonarías: sí o no?".

ESTILO:
- Español latino neutro (casi todo el público es de México y Latinoamérica), coloquial, frases cortas, como si se lo contaras a un amigo. Nada de "vosotros" ni de palabras de España ("vale", "tío", "mola", "flipar", "guay", "pillar") y nunca "coger".
- Conectores naturales: "pero", "el problema es que", "y lo peor", "así que", "por eso".
- Prohibido: "cabe mencionar", "fascinante", "icónico", "épico", "vasto universo", "sin lugar a dudas", "demostrando así", "en resumen", emojis y numeraciones.
- Todos los datos tienen que ser VERDADEROS y comprobables en cómics o películas oficiales: no inventes poderes, armas, escenas ni resultados. Si dudas de un dato, no lo uses. Cita números de cómic, sagas o años solo si aparecen en los DATOS que te paso. Escribe las cifras siempre con dígitos, no con letras.
- Ortografía perfecta en español.
- En cada escena marca 1-2 palabras clave con asteriscos: *PALABRA* (una sola palabra por par de asteriscos).

IMÁGENES: por escena, 3 búsquedas DISTINTAS para Bing Images en inglés (3-6 palabras) que muestren exactamente lo narrado, en el orden en que se cuenta, con el nombre en inglés de quien aparece. Ej.: "Venom eating Spider-Man comic".

METADATOS:
- fuente: el cómic, saga o película REAL en la que se basa todo (título y año). Es lo primero que decides; cuenta solo lo que pasa ahí.
- titulo_youtube: máx. 60 caracteres, concreto e intrigante, con el nombre del personaje; sin asteriscos y sin copiar el nombre del formato. Ej.: "El día que Wolverine mató a todos los X-Men".
- titulo_pantalla: rótulo fijo del vídeo, 3-6 palabras en MAYÚSCULAS que resuman el gancho. Ej.: "WOLVERINE MATÓ A LOS X-MEN".
- descripcion_youtube: 1-2 frases con palabras clave que la gente busca.
- resumen: máx. 20 palabras con los hechos concretos que cuentas.
- personaje: nombre oficial en inglés. universo: "Marvel" o "DC"."""

# Orden pensado: primero la fuente real (ancla los hechos), luego la historia y al final el título.
ESQUEMA_GUION = {
    "type": "object",
    "properties": {
        "personaje": {"type": "string"},
        "universo": {"type": "string", "enum": ["Marvel", "DC", "Videojuegos"]},
        "fuente": {"type": "string"},
        # Sin minItems/maxItems: Groq no los impone al generar, solo valida después y devuelve error 400
        # (= otra llamada pagada). El número de escenas e imágenes se ajusta en local en normalizar_guion().
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "texto": {"type": "string"},
                    "imagenes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["texto", "imagenes"],
                "additionalProperties": False,
            },
        },
        "titulo_youtube": {"type": "string"},
        "titulo_pantalla": {"type": "string"},
        "descripcion_youtube": {"type": "string"},
        "resumen": {"type": "string"},
    },
    "required": ["personaje", "universo", "fuente", "escenas", "titulo_youtube", "titulo_pantalla",
                 "descripcion_youtube", "resumen"],
    "additionalProperties": False,
}


# ============================================================
# UTILIDADES DE TEXTO
# ============================================================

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


@lru_cache(maxsize=1)
def _mapa_alias():
    mapa = {}
    for canon, es in [(c, info[2]) for c, info in PERSONAJES.items()] + [(c, info[2]) for c, info in JUEGOS.items()]:
        for nombre in (canon, es):
            if nombre:
                n = normalizar_texto(nombre)
                mapa[n] = canon
                mapa[n.replace(" ", "")] = canon
    for alias, canon in EXTRA_ALIAS.items():
        mapa[alias] = canon
        mapa[alias.replace(" ", "")] = canon
    return mapa


def clave_personaje(nombre):
    """Nombre canónico (el de PERSONAJES) a partir de cualquier variante: 'Capitán América' -> 'Captain America'."""
    n = normalizar_texto(nombre)
    if not n:
        return ""
    mapa = _mapa_alias()
    return mapa.get(n) or mapa.get(n.replace(" ", "")) or limpiar_texto(nombre)


def nombre_es(personaje):
    info = PERSONAJES.get(personaje) or JUEGOS.get(personaje)
    return (info[2] or personaje) if info else personaje


def universo_de(personaje):
    """Marvel / DC para cómics; la franquicia (p. ej. 'God of War') para videojuegos."""
    if personaje in PERSONAJES:
        return PERSONAJES[personaje][0]
    if personaje in JUEGOS:
        return JUEGOS[personaje][0]
    return NICHO.get(personaje)


def tematica_de(tema):
    return "videojuegos" if tema in JUEGOS else "comics"


def info_formato(clave):
    if clave == "nicho":
        return FORMATO_NICHO
    return FORMATOS.get(clave) or FORMATOS_JUEGOS.get(clave) or FORMATOS["curiosidades"]


def nombre_para_prompt(personaje):
    es = nombre_es(personaje)
    return es if es == personaje else f"{es} ({personaje})"


def es_personaje_ambiguo(personaje):
    ambiguos = {
        "black adam", "flash", "the flash", "cyborg", "joker", "venom",
        "the thing", "punisher", "daredevil", "kingpin",
        "bane", "penguin", "riddler", "electro", "sandman", "lizard",
        "vulture", "black widow", "vision", "falcon", "storm", "cyclops",
        "cable", "domino", "apocalypse", "magneto", "juggernaut", "mystique",
        "beast", "rogue", "gambit", "nightcrawler", "colossus", "kitty pryde",
        "shazam", "catwoman", "two face", "poison ivy", "mr freeze", "lobo",
        "blade", "sentry", "robin", "raven", "knull", "gor", "hela", "drax", "clayface",
    }
    return normalizar_texto(personaje) in ambiguos


# ============================================================
# VOZ Y SINCRONIZACIÓN EXACTA DE SUBTÍTULOS
# ============================================================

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
        print(f"   [!] No se pudo tratar la voz (se usa la original): {e}")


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
        print(f"   [!] No se pudo medir la voz para la mascota: {str(e)[:120]}")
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


# ============================================================
# HISTORIAL (TXT legible) + ESTADÍSTICAS (JSON)
# ============================================================

CLAVES_TXT = {
    "FECHA": "fecha", "ID_GUION": "id_guion", "VIDEO_ID": "video_id", "PERSONAJE": "personaje",
    "TITULO": "titulo", "TÍTULO": "titulo", "FORMATO": "formato", "RIVAL": "rival",
    "RESUMEN": "resumen", "SECUELA_DE": "secuela_de", "FRANQUICIA": "universo", "FUENTE": "fuente",
    "WIKI": "wiki", "MONTAJE": "montaje", "TEMATICA": "tematica", "TEMÁTICA": "tematica",
    "SERIE": "serie", "EPISODIO": "episodio",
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
        resultado.append(v)
    return resultado


def guardar_en_historial(datos, plan, video_id):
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
    """Serie y número del vídeo según su formato: título "... | ¿Quién gana? #12" (máx. 100 caracteres).
    El número es el mayor EPISODIO de esa serie en el historial + 1."""
    serie = SERIE_DE_FORMATO.get(plan.get("formato")) if SERIES else None
    if not serie:
        return datos
    previos = [int(v["episodio"]) for v in videos
               if v.get("serie") == serie and str(v.get("episodio", "")).strip().isdigit()]
    episodio = max(previos, default=0) + 1
    sufijo = f" | {serie} #{episodio}"
    titulo = re.sub(r"\s*\|[^|]*#\d+\s*$", "", datos["titulo_youtube"])  # por si el guion ya traía una serie
    if len(titulo) + len(sufijo) > 100:
        titulo = titulo[:100 - len(sufijo)].rstrip(" |-:,")
    datos.update(serie=serie, episodio=episodio, titulo_youtube=titulo + sufijo)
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


def edad_horas(v):
    try:
        return (datetime.now() - datetime.strptime(v.get("fecha", ""), "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
    except Exception:
        return 9999.0


# ============================================================
# YOUTUBE: CREDENCIALES Y ESTADÍSTICAS
# ============================================================

def obtener_credenciales_youtube(permitir_navegador):
    try:
        import pickle
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("   [!] Faltan las librerías de Google (pip install -r requirements.txt).")
        return None

    creds = None
    if os.path.exists("token_youtube.pickle"):
        try:
            with open("token_youtube.pickle", "rb") as f:
                creds = pickle.load(f)
        except Exception as e:
            print(f"   [!] token_youtube.pickle ilegible: {e}")

    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open("token_youtube.pickle", "wb") as f:
                pickle.dump(creds, f)
            return creds
        except Exception as e:
            print(f"   [!] No se pudo renovar el token de YouTube: {e}")

    if not permitir_navegador or os.getenv("GITHUB_ACTIONS") or not os.path.exists("client_secrets.json"):
        print("   [!] No hay un token de YouTube válido. Ejecuta obtener_token.py en tu PC y actualiza el token en GitHub.")
        return None
    flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES_YOUTUBE)
    creds = flow.run_local_server(port=0)
    with open("token_youtube.pickle", "wb") as f:
        pickle.dump(creds, f)
    return creds


_creds_youtube = None


def crear_servicio_youtube(permitir_navegador=True):
    global _creds_youtube
    creds = obtener_credenciales_youtube(permitir_navegador)
    if not creds:
        return None
    _creds_youtube = creds
    try:
        from googleapiclient.discovery import build
        return build("youtube", "v3", credentials=creds, cache_discovery=False)
    except Exception as e:
        print(f"   [!] No se pudo iniciar la API de YouTube: {e}")
        return None


def leer_estadisticas_api(servicio, ids):
    resultado = {}
    for i in range(0, len(ids), 50):
        resp = servicio.videos().list(part="statistics", id=",".join(ids[i:i + 50]), maxResults=50).execute()
        for item in resp.get("items", []):
            s = item.get("statistics", {})
            resultado[item["id"]] = {
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comentarios": int(s.get("commentCount", 0)),
            }
    return resultado


def actualizar_estadisticas(videos, stats, youtube):
    """Descarga las visitas reales (1 unidad de cuota por cada 50 vídeos). Devuelve True si cambió algo."""
    ahora = time.time()
    ids = [v["video_id"] for v in videos
           if id_valido(v.get("video_id")) and ahora - stats.get(v["video_id"], {}).get("ts", 0) > 6 * 3600]
    if not ids:
        return False

    servicios = []
    if youtube is not None:
        servicios.append(("token", youtube))
    if YOUTUBE_API_KEY:
        try:
            from googleapiclient.discovery import build
            servicios.append(("api_key", build("youtube", "v3", developerKey=YOUTUBE_API_KEY, cache_discovery=False)))
        except Exception:
            pass

    for nombre, servicio in servicios:
        try:
            datos = leer_estadisticas_api(servicio, ids)
        except Exception as e:
            texto = str(e)
            if nombre == "token" and ("insufficient" in texto.lower() or "403" in texto):
                print("   ℹ️ El token de YouTube solo tiene permiso de subida. Para que el bot aprenda de tus visitas,\n"
                      "      ejecuta obtener_token.py otra vez y sube el token_youtube.pickle nuevo al repositorio.")
            else:
                print(f"   [!] No se pudieron leer las visitas ({nombre}): {texto[:160]}")
            continue
        for vid in ids:
            if vid in datos:
                stats[vid] = {**stats.get(vid, {}), **datos[vid], "ts": ahora}
            else:
                stats.setdefault(vid, {})["ts"] = ahora  # borrado o privado
        print(f"   📈 Visitas actualizadas de {len(datos)} vídeos.")
        return True
    return False


def _consulta_analytics(servicio, **kwargs):
    return servicio.reports().query(ids="channel==MINE", startDate="2020-01-01",
                                    endDate=datetime.now().strftime("%Y-%m-%d"), **kwargs).execute()


def actualizar_retencion(videos, stats):
    """Retención real (YouTube Analytics): enganche (engagedViews / views = los que no deslizan al empezar),
    % medio visto, segundos medios y curva de audiencia.
    YouTube tarda ~2-3 días en tener estos datos: solo se piden para vídeos de más de 48 h, una vez al día,
    y se dejan de pedir a los 21 días (ya no cambian). Devuelve True si cambió algo."""
    if _creds_youtube is None:
        return False
    ahora = time.time()
    ids = [v["video_id"] for v in videos
           if id_valido(v.get("video_id")) and 48 <= edad_horas(v) <= 21 * 24
           and ahora - stats.get(v["video_id"], {}).get("ret_ts", 0) > 20 * 3600]
    if not ids:
        return False
    try:
        from googleapiclient.discovery import build
        servicio = build("youtubeAnalytics", "v2", credentials=_creds_youtube, cache_discovery=False)
        filas = []
        for i in range(0, len(ids), 50):
            lote = ids[i:i + 50]
            resp = _consulta_analytics(servicio, metrics="views,engagedViews,averageViewDuration,averageViewPercentage",
                                       dimensions="video", filters="video==" + ",".join(lote),
                                       sort="-views", maxResults=len(lote))
            filas += resp.get("rows") or []
    except Exception as e:
        texto = str(e).lower()
        if "accessnotconfigured" in texto or "has not been used" in texto or "is disabled" in texto:
            print("   ℹ️ Activa la 'YouTube Analytics API' en Google Cloud Console (mismo proyecto que client_secrets.json).")
        elif "insufficient" in texto or "scope" in texto or "forbidden" in texto:
            print("   ℹ️ Sin permiso de YouTube Analytics: ejecuta obtener_token.py otra vez y sube el\n"
                  "      token_youtube.pickle nuevo al repositorio para que el bot mida la retención.")
        else:
            print(f"   [!] No se pudo leer la retención: {str(e)[:160]}")
        return False

    cambiado = 0
    for vid, vistas, enganchadas, seg, pct in filas:
        if not pct:
            continue
        info = stats.setdefault(vid, {})
        info.update({"pct_visto": round(float(pct), 1), "seg_vistos": round(float(seg), 1), "ret_ts": ahora})
        if vistas and enganchadas is not None and float(vistas) >= 50:
            info["enganche"] = round(float(enganchadas) / float(vistas), 3)
        duracion = float(seg) / (float(pct) / 100.0)
        try:  # curva: qué parte de la audiencia sigue en cada 10 % del vídeo (>100 % = la gente lo repite)
            puntos = _consulta_analytics(servicio, metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio",
                                         filters=f"video=={vid}").get("rows") or []
            if puntos:
                def en(x):
                    return min(puntos, key=lambda r: abs(float(r[0]) - x))[1]
                info["curva"] = [round(float(en(x / 10)) * 100) for x in range(0, 11)]
                info["ret_3s"] = round(float(en(min(1.0, 3.0 / max(duracion, 3.0)))) * 100)
        except Exception:
            pass
        cambiado += 1
    for vid in ids:  # sin filas = YouTube aún no tiene datos: se vuelve a probar mañana
        stats.setdefault(vid, {}).setdefault("ret_ts", 0)
        if not any(f[0] == vid for f in filas):
            stats[vid]["ret_ts"] = ahora - 8 * 3600
    if cambiado:
        print(f"   ⏱️ Retención actualizada de {cambiado} vídeos.")
    return cambiado > 0


def videos_con_stats(videos):
    return [v for v in videos if isinstance(v.get("views"), int) and edad_horas(v) >= HORAS_MIN_STATS]


def puntuacion_video(v, media_enganche):
    """Log-visitas + el enganche respecto a la media del canal (convertido a log-visitas con PESO_ENGANCHE).
    El enganche depende del gancho y del tema, no de la suerte del día, así que separa antes lo bueno de lo malo."""
    p = math.log1p(v["views"])
    if media_enganche is not None and isinstance(v.get("enganche"), (int, float)):
        p += PESO_ENGANCHE * (v["enganche"] - media_enganche)
    return p


def multiplicadores(videos, campo):
    """Cuánto rinde cada personaje/formato respecto a la media del canal (media suavizada de puntuacion_video).
    x1.0 = normal, x2.0 = suele sacar ~el doble. Con pocos datos se queda cerca de 1."""
    datos = videos_con_stats(videos)
    if len(datos) < MIN_VIDEOS_STATS:
        return {}
    enganches = [v["enganche"] for v in datos if isinstance(v.get("enganche"), (int, float))]
    media_eng = statistics.mean(enganches) if len(enganches) >= 5 else None
    puntos = [(v, puntuacion_video(v, media_eng)) for v in datos]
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


# ============================================================
# ELECCIÓN DEL TEMA (popularidad + tendencias + visitas reales)
# ============================================================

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
    universo = PERSONAJES.get(personaje, ("Marvel",))[0]
    mismo_universo = rng.random() < 0.8  # del mismo universo suelen haberse enfrentado de verdad: menos inventos
    usados = {clave_personaje(v.get("rival")) for v in videos
              if v.get("rival") and clave_personaje(v.get("personaje")) == personaje}
    pesos = {n: PESO_TIER[t] for n, (u, t, _) in PERSONAJES.items()
             if n != personaje and t in ("S", "A") and (u == universo) == mismo_universo and n not in usados}
    return eleccion_ponderada(pesos) or rng.choice([n for n in PERSONAJES if n != personaje])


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


def planificar_juego(videos, plan, mult_p, mult_f):
    plan["tematica"] = "videojuegos"
    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {tema: PESO_TIER[tier] * (BOOST_TENDENCIA if tema in TENDENCIA_JUEGOS else 1.0) * mult_p.get(tema, 1.0)
             for tema, (_, tier, _, _, _) in JUEGOS.items() if tema not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(JUEGOS))
    con_historia = JUEGOS[plan["personaje"]][4]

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


def planificar_video(videos, forzar_tematica=None):
    explorar = rng.random() < PROB_EXPLORACION
    mult_p = {} if explorar else multiplicadores(videos, "personaje")
    mult_f = {} if explorar else multiplicadores(videos, "formato")
    plan = {"personaje": None, "formato": None, "rival": None, "secuela_de": None, "parte": None,
            "exploracion": explorar, "tematica": "comics"}

    if forzar_tematica == "videojuegos":
        return planificar_juego(videos, plan, mult_p, mult_f)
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

    if forzar_tematica is None and rng.random() < prob_videojuegos(videos, explorar):
        return planificar_juego(videos, plan, mult_p, mult_f)

    if rng.random() < max(0.04, min(0.25, PROB_NICHO * mult_f.get("nicho", 1.0))):
        usados = {normalizar_texto(v.get("personaje")) for v in videos}
        libres = [n for n in NICHO if normalizar_texto(n) not in usados]
        plan["formato"] = "nicho"
        plan["personaje"] = rng.choice(libres) if libres else None  # sin libres, que elija la IA
        return plan

    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {nombre: PESO_TIER[tier] * (BOOST_TENDENCIA if nombre in TENDENCIA else 1.0) * mult_p.get(nombre, 1.0)
             for nombre, (_, tier, _) in PERSONAJES.items() if nombre not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(PERSONAJES))

    ultimos = [v.get("formato") for v in videos[-2:]]
    hechos = {(clave_personaje(v.get("personaje")), v.get("formato")) for v in videos}
    pesos_f = {}
    for clave, f in FORMATOS.items():
        w = f["peso"] * mult_f.get(clave, 1.0)
        if clave in ultimos:
            w *= 0.35
        if (plan["personaje"], clave) in hechos:
            w *= 0.3
        pesos_f[clave] = w
    plan["formato"] = eleccion_ponderada(pesos_f)
    if plan["formato"] == "versus":
        plan["rival"] = elegir_rival(plan["personaje"], videos)
    return plan


# ============================================================
# DATOS REALES (Wikipedia): el guion se basa en hechos, no en la memoria de la IA
# ============================================================
# gpt-oss no se sabe los cómics al detalle: sin datos se inventa poderes y escenas (comprobado).
# Con un fragmento real del artículo (~650 tokens) el guion cuenta cosas que pasaron de verdad.

WIKI_API = "https://en.wikipedia.org/w/api.php"
# Wikipedia pide que los bots se identifiquen. Opcional: pon en WIKI_CONTACTO la URL de tu canal (menos bloqueos 429).
WIKI_CONTACTO = ""
WIKI_HEADERS = {"User-Agent": f"CuriosGeekerasBot/1.0 ({WIKI_CONTACTO or 'YouTube Shorts sobre comics'}) python-requests"}
MAX_CONTEXTO = 2600  # caracteres de Wikipedia por guion


SECCIONES_IGNORADAS = ("see also", "references", "external links", "notes", "further reading", "bibliography",
                       "in other media", "reception", "collected editions", "footnotes", "citations")

# Identidades con varios portadores: el artículo genérico mezcla versiones (p. ej. hay un Nightwing kryptoniano)
WIKI_TITULOS = {
    "Nightwing": "Dick Grayson", "The Flash": "Barry Allen", "Green Lantern": "Hal Jordan",
    "Reverse-Flash": "Eobard Thawne", "Hawkeye": "Hawkeye (Clint Barton)",
    "Black Widow": "Black Widow (Natasha Romanova)", "Captain Marvel": "Carol Danvers",
    "Winter Soldier": "Bucky Barnes", "Supergirl": "Supergirl (Kara Zor-El)",
    "Ghost Rider": "Ghost Rider (Johnny Blaze)", "Red Hood": "Jason Todd",
    "Batman Who Laughs": "The Batman Who Laughs", "Ant-Man": "Ant-Man (Scott Lang)",
    "Spider-Gwen": "Spider-Woman (Gwen Stacy)", "Blue Beetle": "Blue Beetle (Jaime Reyes)",
    "Shazam": "Shazam (DC Comics)",
    "The Thing": "Thing (Marvel Comics)",  # "The Thing (character)" es el alien de la película de Carpenter
}
PALABRAS_PELEA = ("fight", "fought", "battle", "defeat", "kill", "duel", "clash", "beat")


def _wiki(params, intentos=3):
    for intento in range(intentos):
        respuesta = requests.get(WIKI_API, params={"format": "json", "formatversion": 2, **params},
                                 headers=WIKI_HEADERS, timeout=15)
        if respuesta.status_code == 429 and intento < intentos - 1:  # Wikipedia limita ráfagas: esperar y repetir
            try:
                espera = float(respuesta.headers.get("Retry-After", ""))
            except ValueError:
                espera = 3.0 * (intento + 1)
            time.sleep(min(15.0, max(1.0, espera)))
            continue
        respuesta.raise_for_status()
        return respuesta.json()
    return {}


def _resolver_titulo(consulta, titulo):
    saltos = {r["from"]: r["to"] for r in consulta.get("normalized", []) + consulta.get("redirects", [])}
    for _ in range(3):
        titulo = saltos.get(titulo, titulo)
    return titulo


def _es_pagina_de_comic(pagina):
    if not pagina or pagina.get("missing") or "disambiguation" in (pagina.get("pageprops") or {}):
        return False
    descripcion = (pagina.get("description") or "").lower()
    return any(k in descripcion for k in ("comic", "character", "superhero", "supervillain", "villain"))


@lru_cache(maxsize=32)
def localizar_articulos(personaje, universo=None):
    """En UNA petición: artículo del personaje y, si existe aparte, el de sus versiones alternativas."""
    principales = [c for c in (WIKI_TITULOS.get(personaje), f"{personaje} (character)",
                               f"{personaje} ({universo} Comics)" if universo else None, f"{personaje} (comics)", personaje) if c]
    alternativas = [f"Alternative versions of {personaje}", f"Alternative versions of the {personaje}"]
    consulta = _wiki({"action": "query", "titles": "|".join(principales + alternativas), "redirects": 1,
                      "prop": "description|pageprops"}).get("query", {})
    paginas = {p["title"]: p for p in consulta.get("pages", [])}
    principal = next((t for t in (_resolver_titulo(consulta, c) for c in principales)
                      if _es_pagina_de_comic(paginas.get(t))), None)
    if not principal:
        nucleo = nucleo_nombre(personaje) or normalizar_texto(personaje)
        busqueda = _wiki({"action": "query", "list": "search", "srlimit": 5,
                          "srsearch": f"{personaje} {universo or ''} Comics character"})
        principal = next((r["title"] for r in busqueda.get("query", {}).get("search", [])
                          if nucleo and nucleo in normalizar_texto(r["title"])), None)
    alternativo = None
    for candidato in alternativas:
        t = _resolver_titulo(consulta, candidato)  # a veces redirige al artículo principal: entonces no cuenta
        # "Alternative versions of Thor" redirige a "Thor", el dios nórdico: solo vale si es un artículo de
        # versiones alternativas o una página de cómic (si no, el guion se escribía sobre la mitología, inventado)
        valido = "alternative versions" in t.lower() or _es_pagina_de_comic(paginas.get(t))
        if paginas.get(t) and not paginas[t].get("missing") and t != principal and valido:
            alternativo = t
            break
    return principal, alternativo


@lru_cache(maxsize=64)
def _extracto(titulo):
    paginas = _wiki({"action": "query", "prop": "extracts", "explaintext": 1, "exsectionformat": "wiki",
                     "redirects": 1, "titles": titulo}).get("query", {}).get("pages", [])
    return (paginas[0].get("extract") or "") if paginas else ""


def _secciones(texto):
    partes = re.split(r"^(={2,5})\s*(.+?)\s*\1\s*$", texto, flags=re.MULTILINE)
    secciones = [(1, "Introduction", partes[0].strip())]
    for i in range(1, len(partes) - 2, 3):
        secciones.append((len(partes[i]), partes[i + 1].strip(), partes[i + 2].strip()))
    return secciones


def _fragmentos(texto, claves=None, ignoradas=SECCIONES_IGNORADAS):
    """Secciones (a cualquier nivel) cuyo título contiene alguna clave, con sus subsecciones.
    Sin claves: todas (en 'Alternative versions of X' cada sección es una versión distinta).
    Las subsecciones cortas se agrupan para que no se pierdan."""
    secciones = _secciones(texto)
    fragmentos, i = [], 0
    while i < len(secciones):
        nivel, titulo, cuerpo = secciones[i]
        nombre = titulo.lower()
        if nivel < 2 or any(k in nombre for k in ignoradas) or (claves and not any(k in nombre for k in claves)):
            i += 1
            continue
        grupo, j = [(titulo, cuerpo)], i + 1
        while j < len(secciones) and secciones[j][0] > nivel:
            if not any(k in secciones[j][1].lower() for k in ignoradas):
                grupo.append((f"{titulo} / {secciones[j][1]}", secciones[j][2]))
            j += 1
        largos = [(etiqueta, c) for etiqueta, c in grupo if len(c) >= 250]
        if largos:
            fragmentos += largos
        else:
            junto = "\n".join(f"{etiqueta.split(' / ')[-1]}: {c}" for etiqueta, c in grupo if c)
            if len(junto) >= 250:
                fragmentos.append((titulo, junto))
        i = j
    return fragmentos


def _recorte_inicio(texto, maximo):
    """Primeros párrafos hasta 'maximo' caracteres, cortando en un punto si hace falta."""
    resultado = ""
    for p in (p.strip() for p in texto.split("\n") if p.strip()):
        if len(resultado) + len(p) + 1 > maximo:
            if not resultado:
                corte = p[:maximo]
                resultado = corte[: corte.rfind(". ") + 1] or corte
            break
        resultado = f"{resultado}\n{p}" if resultado else p
    return resultado


def _recorte_aleatorio(cuerpo, maximo):
    """Ventana aleatoria de párrafos seguidos: el mismo artículo da vídeos distintos."""
    parrafos = [p.strip() for p in cuerpo.split("\n") if len(p.strip()) > 60] or [cuerpo]
    total = sum(len(p) for p in parrafos)
    validos = [i for i in range(len(parrafos)) if sum(len(p) for p in parrafos[i:]) >= min(1200, total)]
    inicio = rng.choice(validos) if validos else 0
    trozo, acumulado = [], 0
    for p in parrafos[inicio:]:
        if trozo and acumulado + len(p) > maximo:
            break
        trozo.append(p[:maximo])
        acumulado += len(p)
    return "\n".join(trozo)


def contexto_real(personaje, formato, videos, maximo=MAX_CONTEXTO):
    """Fragmento de Wikipedia para el guion. Devuelve (texto, etiqueta), (None, None) si no hay datos,
    o (None, "sin_alternativas") si se pidió un universo alternativo que no está documentado."""
    try:
        if personaje in JUEGOS:
            principal = JUEGOS[personaje][3]
            texto = _extracto(principal)
            if not texto:
                return None, None
            fragmentos = [(f"{principal} — {h}", c) for h, c in
                          _fragmentos(texto, SECCIONES_JUEGOS.get(formato), SECCIONES_IGNORADAS_JUEGOS)]
            if formato == "vj_record":  # sin ventas ni récords reales, la IA se los inventa (comprobado)
                fragmentos = [f for f in fragmentos if sum(f[1].lower().count(x) for x in PALABRAS_CIFRAS) >= 3]
            if not fragmentos and formato in ("vj_lore", "vj_polemica", "vj_record", "vj_secretos"):
                return None, "sin_seccion"  # el artículo no lo documenta: mejor otro formato que inventar
            if not fragmentos:
                fragmentos = [(f"{principal} — {h}", c) for h, c in
                              _fragmentos(texto, SECCIONES_JUEGOS["vj_curiosidades"], SECCIONES_IGNORADAS_JUEGOS)]
            if not fragmentos:  # cualquier sección con contenido antes que solo la introducción
                fragmentos = [(f"{principal} — {h}", c) for h, c in _fragmentos(texto, None, SECCIONES_IGNORADAS_JUEGOS)]
            if not fragmentos:
                fragmentos = [(f"{principal} — Introduction", _secciones(texto)[0][2])]
            alternativo = None
        else:
            principal, alternativo = localizar_articulos(personaje, universo_de(personaje))
            if not principal:
                return None, None
            fragmentos = []
        if personaje in JUEGOS:
            pass
        elif formato in ("what_if", "version_rota"):
            if alternativo:
                fragmentos = [(f"{alternativo} — {h}", c) for h, c in _fragmentos(_extracto(alternativo))]
            if not fragmentos:
                fragmentos = [(f"{principal} — {h}", c)
                              for h, c in _fragmentos(_extracto(principal), SECCIONES_FORMATO[formato])]
            if not fragmentos:
                return None, "sin_alternativas"
        else:
            texto = _extracto(principal)
            elegidos = (_fragmentos(texto, SECCIONES_FORMATO.get(formato, SECCIONES_FORMATO["nicho"]))
                        or _fragmentos(texto, SECCIONES_FORMATO["nicho"]))
            fragmentos = [(f"{principal} — {h}", c) for h, c in elegidos]
            if not fragmentos and texto:
                fragmentos = [(f"{principal} — Introduction", _secciones(texto)[0][2])]
        if not fragmentos:
            return None, None
    except Exception as e:
        print(f"   [!] Wikipedia no disponible ({str(e)[:80]}): el guion se basará en lo que sepa la IA.")
        return None, None
    clave = clave_personaje(personaje)
    usados = {normalizar_texto(v.get("wiki")) for v in videos if v.get("wiki") and clave_personaje(v.get("personaje")) == clave}
    frescos = [f for f in fragmentos if normalizar_texto(f[0]) not in usados] or fragmentos

    def peso(fragmento):
        # Las secciones largas suelen ser las versiones/historias más famosas (= más visitas)
        w = len(fragmento[1]) ** 0.7
        if formato == "pelea_real":
            w *= 1 + sum(fragmento[1].lower().count(p) for p in PALABRAS_PELEA)
        if formato == "vj_record":  # los trozos con ventas y récords, no las críticas
            w *= 1 + 2 * sum(fragmento[1].lower().count(p) for p in PALABRAS_CIFRAS)
        return w

    etiqueta, cuerpo = rng.choices(frescos, weights=[peso(f) for f in frescos], k=1)[0]
    # La introducción del artículo siempre va: creadores, primera aparición y lo esencial del personaje
    intro = _recorte_inicio(_secciones(_extracto(principal))[0][2], min(700, maximo // 3)) if etiqueta.split(" — ")[-1] != "Introduction" else ""
    partes = [f"[{principal} — Introduction]\n{intro}"] if intro else []
    partes.append(f"[{etiqueta}]\n{_recorte_aleatorio(cuerpo, maximo - len(intro))}")
    return "\n\n".join(partes), etiqueta


def obtener_contexto(plan, videos):
    if not plan.get("personaje"):
        return None, None
    print("\n📚 Buscando datos reales en Wikipedia...")
    if plan.get("tematica") == "videojuegos":
        texto, etiqueta = contexto_real(plan["personaje"], plan["formato"], videos)
        if etiqueta == "sin_seccion":
            print(f"   ℹ️ Wikipedia no documenta '{plan['formato']}' para {plan['personaje']}: cambio a curiosidades.")
            plan["formato"] = "vj_curiosidades"
            texto, etiqueta = contexto_real(plan["personaje"], "vj_curiosidades", videos)
    elif plan.get("rival"):  # duelo: los poderes de los dos
        texto_a, etiqueta = contexto_real(plan["personaje"], "versus", videos, MAX_CONTEXTO // 2)
        texto_b, _ = contexto_real(plan["rival"], "versus", videos, MAX_CONTEXTO // 2)
        texto = "\n\n".join(t for t in (texto_a, texto_b) if t) or None
    else:
        texto, etiqueta = contexto_real(plan["personaje"], plan["formato"], videos)
        if etiqueta == "sin_alternativas":
            # Sin versiones alternativas documentadas, un "¿Qué pasaría si...?" acabaría inventado
            print("   ℹ️ No hay versiones alternativas documentadas: cambio a 'historia oscura' (hechos reales).")
            plan["formato"] = "oscuro"
            texto, etiqueta = contexto_real(plan["personaje"], "oscuro", videos)
        if not texto and plan["formato"] == "nicho":  # sin datos de este personaje de culto: probar con otros
            usados = {normalizar_texto(v.get("personaje")) for v in videos} | {normalizar_texto(plan["personaje"])}
            libres = [n for n in NICHO if normalizar_texto(n) not in usados]
            for otro in rng.sample(libres, k=min(2, len(libres))):
                texto, etiqueta = contexto_real(otro, "nicho", videos)
                if texto:
                    print(f"   ℹ️ Sin datos de {plan['personaje']}: cambio a {otro}.")
                    plan["personaje"] = otro
                    break
    print(f"   ✅ {etiqueta} ({len(texto)} caracteres)" if texto else "   ℹ️ Sin datos de Wikipedia para este tema.")
    return texto, (etiqueta if texto else None)


# ============================================================
# GUION (1 llamada a Groq con salida JSON estricta)
# ============================================================

def ya_contado_sobre(videos, personaje, maximo=6):
    clave = clave_personaje(personaje)
    items = []
    for v in reversed(videos):
        if clave_personaje(v.get("personaje")) != clave:
            continue
        detalle = v.get("resumen") or " ".join((v.get("escenas") or [])[:2])
        titulo = sin_asteriscos(v.get("titulo"))
        if v.get("fuente"):
            titulo = f"{titulo} [{sin_asteriscos(v['fuente'])}]"
        linea = " — ".join(x for x in (titulo, sin_asteriscos(detalle)) if x)
        if linea:
            items.append(recortar(linea, 230))
        if len(items) >= maximo:
            break
    return items


def titulos_recientes(videos, excluir=None, maximo=8):
    clave = clave_personaje(excluir) if excluir else None
    resultado = []
    for v in reversed(videos):
        if clave and clave_personaje(v.get("personaje")) == clave:
            continue
        t = sin_asteriscos(v.get("titulo"))
        if t:
            resultado.append(recortar(t, 90))
        if len(resultado) >= maximo:
            break
    return resultado


def personajes_nicho_usados(videos, maximo=40):
    resultado = []
    for v in reversed(videos):
        p = limpiar_texto(v.get("personaje"))
        if p and clave_personaje(p) not in PERSONAJES and clave_personaje(p) not in JUEGOS and p not in resultado:
            resultado.append(p)
        if len(resultado) >= maximo:
            break
    return resultado


def construir_prompt_usuario(plan, videos, contexto=None):
    p = plan.get("personaje")
    formato = info_formato(plan["formato"])
    nombre_corto = nombre_es(p) if p else "el personaje"
    rival = nombre_es(plan["rival"]) if plan.get("rival") else ""
    partes = []

    if not p:
        usados = personajes_nicho_usados(videos)
        partes.append("PERSONAJE: elígelo tú. Uno POCO CONOCIDO de Marvel o DC con un poder o una historia alucinante "
                      "(nada de los famosos de siempre)."
                      + (f" Ya usados, prohibido repetir: {', '.join(usados)}." if usados else ""))
    elif p in JUEGOS:
        partes.append(f"TEMA (videojuegos): {nombre_para_prompt(p)} — saga {JUEGOS[p][0]}")
    else:
        universo = universo_de(p)
        partes.append(f"PERSONAJE: {nombre_para_prompt(p)}" + (f" ({universo})" if universo else ""))
    if rival:
        partes.append(f"RIVAL: {nombre_para_prompt(plan['rival'])}")
    partes.append(f"FORMATO: {formato['nombre']}")
    partes.append("GUÍA POR ESCENA: " + formato["guia"].format(p=nombre_corto, rival=rival or "su rival"))
    if plan.get("secuela_de"):
        partes.append(f"ES LA PARTE {plan['parte']} de «{plan['secuela_de']}», que funcionó muy bien: mismo personaje y "
                      f"enfoque, pero otra historia u otros datos. titulo_youtube debe terminar en \"(Parte {plan['parte']})\".")
    if p:
        ya = ya_contado_sobre(videos, p)
        if ya:
            partes.append(f"YA CONTADO SOBRE {nombre_corto.upper()} (no repitas estos hechos):\n" + "\n".join(f"- {x}" for x in ya))
    recientes = titulos_recientes(videos, excluir=p)
    if recientes:
        partes.append("ÚLTIMOS TÍTULOS DEL CANAL (no repitas su enfoque ni su estructura):\n" + "\n".join(f"- {t}" for t in recientes))
    if contexto:
        partes.append("DATOS REALES (Wikipedia, en inglés). Cuenta SOLO hechos que aparezcan aquí, elige lo más "
                      "impactante y escríbelo en español. La guía por escena es orientativa: si los DATOS no cubren un "
                      "paso, cuenta otro hecho real de los DATOS en su lugar (si no hay nada más fuerte para la "
                      "escena 2, cuenta el origen o el contexto); nunca rellenes con inventos. Un guion menos "
                      "espectacular pero verdadero es mejor que uno inventado: se comprueba escena a escena:\n<<<\n"
                      + contexto + "\n>>>")
    return "\n\n".join(partes)


_cliente_groq = None


def cliente_groq():
    global _cliente_groq
    if _cliente_groq is None:
        if not GROQ_API_KEY:
            raise RuntimeError("Falta GROQ_API_KEY: pégala al principio de tiktokauto_friki.py.")
        from groq import Groq
        _cliente_groq = Groq(api_key=GROQ_API_KEY, max_retries=2)
    return _cliente_groq


def llamar_groq(mensajes):
    kwargs = {
        "model": MODELO_GUION,
        "messages": mensajes,
        "temperature": 0.85,
        "max_completion_tokens": MAX_TOKENS_GUION,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "guion_short", "strict": True, "schema": ESQUEMA_GUION}},
    }
    if MODELO_GUION.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = ESFUERZO_RAZONAMIENTO
        kwargs["include_reasoning"] = False
    return cliente_groq().chat.completions.create(**kwargs)


def imprimir_uso(respuesta):
    uso = getattr(respuesta, "usage", None)
    if not uso:
        return
    detalles = getattr(uso, "completion_tokens_details", None)
    razonamiento = getattr(detalles, "reasoning_tokens", None) if detalles else None
    extra = f" (razonamiento {razonamiento})" if razonamiento else ""
    print(f"   📊 Tokens: entrada {uso.prompt_tokens} · salida {uso.completion_tokens}{extra} · total {uso.total_tokens}")


PROMPT_VERIFICADOR = """Eres verificador de datos de un canal de YouTube. Te paso unos DATOS (Wikipedia, en inglés) y el guion de un Short en español. Para cada escena decide si sus HECHOS CONCRETOS están en los DATOS (vale si están resumidos, traducidos o dichos con otras palabras).
- respaldada = false SOLO si la escena afirma un hecho concreto (un suceso, una escena, un objeto, un poder, un lugar, una fecha, una persona o una causa) que no aparece en los DATOS o que los contradice.
- respaldada = true para todo lo que no es un hecho concreto: valoraciones generales ("cambió la saga para siempre", "se volvió un fenómeno"), opiniones, preguntas, remates, frases de transición ("pero lo peor es que…") y comparaciones en condicional ("ganaría", "podría") basadas en habilidades que sí están en los DATOS.
- motivo: máx. 15 palabras; si no está respaldada, di qué hecho es inventado."""

ESQUEMA_VERIFICACION = {
    "type": "object",
    "properties": {
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"n": {"type": "integer"}, "respaldada": {"type": "boolean"}, "motivo": {"type": "string"}},
                "required": ["n", "respaldada", "motivo"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["escenas"],
    "additionalProperties": False,
}


def escenas_inventadas(datos, contexto):
    """Pide a la IA que compare cada escena con los DATOS. Devuelve [(n.º de escena, motivo)] de las no respaldadas.
    Si la verificación falla (red, límite de tokens), no bloquea el vídeo: siguen valiendo las otras comprobaciones."""
    if not VERIFICAR_HECHOS or not contexto:
        return []
    guion = "\n".join(f"{n}. {sin_asteriscos(e['texto'])}" for n, e in enumerate(datos["escenas"], start=1))
    kwargs = {
        "model": MODELO_GUION,
        "messages": [{"role": "system", "content": PROMPT_VERIFICADOR},
                     {"role": "user", "content": f"DATOS:\n<<<\n{contexto}\n>>>\n\nGUION:\n{guion}"}],
        "temperature": 0.0,
        "max_completion_tokens": MAX_TOKENS_VERIFICACION,
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": "verificacion", "strict": True, "schema": ESQUEMA_VERIFICACION}},
    }
    if MODELO_GUION.startswith("openai/gpt-oss"):
        kwargs["reasoning_effort"] = "low"
        kwargs["include_reasoning"] = False
    resultado = None
    for intento in range(3):
        try:
            respuesta = cliente_groq().chat.completions.create(**kwargs)
            imprimir_uso(respuesta)
            resultado = extraer_json(respuesta.choices[0].message.content) or {}
            break
        except Exception as e:
            # 429 = límite de 8.000 tokens/minuto (la verificación llega justo tras el guion): esperar y repetir
            if ("429" in str(e) or "rate limit" in str(e).lower()) and intento < 2:
                print("   ⏳ Límite de tokens por minuto de Groq: espero 30 s para verificar.")
                time.sleep(30)
                continue
            print(f"   [!] No se pudo verificar el guion (se publica con las otras comprobaciones): {str(e)[:160]}")
            return []
    total = len(datos["escenas"])
    return [(int(x["n"]), recortar(limpiar_texto(x.get("motivo")), 120)) for x in resultado.get("escenas") or []
            if isinstance(x, dict) and x.get("respaldada") is False and str(x.get("n", "")).isdigit()
            and 1 <= int(x["n"]) <= total]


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


PALABRAS_GENERICAS = {"the", "el", "la", "los", "de", "del", "al", "que", "doctor", "captain", "capitan",
                      "capitana", "mister", "mr", "professor", "profesor", "man", "who"}
# Palabras que por sí solas no identifican al personaje ("green", "cazador"...): exigen el nombre completo
PALABRAS_DEBILES = {"green", "red", "black", "blue", "silver", "white", "dark", "two", "dos", "scarlet", "ghost",
                    "human", "moon", "winter", "iron", "star", "ant", "she", "marvel", "cosa", "soldado", "beast",
                    "boy", "poison", "reverse", "laughs", "rie", "hunter", "cazador", "conqueror", "conquistador"}


def nucleo_nombre(nombre):
    """Palabra que identifica al personaje: 'Doctor Doom' -> 'doom', 'Kraven el Cazador' -> 'kraven'."""
    return next((w for w in normalizar_texto(nombre).split()
                 if len(w) >= 3 and w not in PALABRAS_GENERICAS | PALABRAS_DEBILES), None)


def asegurar_nombre_en_titulo(titulo, personaje):
    """El nombre del personaje en el título es lo que te hace aparecer en las búsquedas."""
    palabras = normalizar_texto(titulo).split()
    t = f" {' '.join(palabras)} "
    for nombre in {personaje, nombre_es(personaje)}:
        n = normalizar_texto(nombre)
        if not n:
            continue
        if f" {n} " in t or f" {n.replace(' ', '')} " in t:
            return titulo
        nucleo = nucleo_nombre(nombre)
        if nucleo and nucleo in palabras:
            return titulo
    return f"{nombre_es(personaje)}: {titulo}"[:100]


def limitar_resaltados(texto, maximo=2):
    """Máximo 2 palabras en amarillo por escena (si todo se resalta, nada destaca)."""
    contador = 0

    def sustituir(m):
        nonlocal contador
        palabra = m.group(1).strip()
        if " " in palabra or not palabra:   # frases enteras marcadas: sin resaltar
            return m.group(1)
        contador += 1
        return f"*{palabra}*" if contador <= maximo else palabra

    return re.sub(r"\*([^*\n]+?)\*", sustituir, texto)


def normalizar_guion(datos, plan):
    """Valida y arregla el JSON en local (evita repetir llamadas a la IA por fallos menores)."""
    if not isinstance(datos, dict):
        return None
    escenas = datos.get("escenas")
    if not isinstance(escenas, list) or len(escenas) < TOTAL_ESCENAS - 1:
        return None
    if len(escenas) > TOTAL_ESCENAS:  # sobran: se conserva la última, que es la que lleva la pregunta final
        escenas = escenas[:TOTAL_ESCENAS - 1] + escenas[-1:]
    personaje = plan.get("personaje") or limpiar_texto(datos.get("personaje"))
    if not personaje:
        return None

    limpias = []
    for e in escenas:
        if not isinstance(e, dict):
            return None
        texto = limitar_resaltados(limpiar_texto(e.get("texto")))
        if len(texto.split()) < 3:
            return None
        consultas = list(dict.fromkeys(sin_asteriscos(q) for q in (e.get("imagenes") or []) if sin_asteriscos(q)))
        if not consultas:
            consultas = [f"{personaje} comic art"]
        if len(consultas) < 2:
            consultas.append(f"{consultas[0]} comic panel")
        limpias.append({"texto": texto, "imagenes": consultas[:MAX_IMAGENES_ESCENA]})

    universo = universo_de(personaje) or (datos.get("universo") if datos.get("universo") in ("Marvel", "DC") else "Marvel")
    titulo = sin_asteriscos(datos.get("titulo_youtube")).replace("<", "").replace(">", "")
    titulo = asegurar_nombre_en_titulo(titulo or f"Lo que nadie te contó de {nombre_es(personaje)}", personaje)
    if plan.get("parte") and f"(parte {plan['parte']})" not in titulo.lower():
        titulo = f"{titulo[:88].rstrip()} (Parte {plan['parte']})"
    rotulo = limpiar_texto(datos.get("titulo_pantalla")) or " ".join(sin_asteriscos(limpias[0]["texto"]).split()[:6])

    gancho = limpias[0]["texto"].lstrip("*¡ ")
    final = limpias[-1]["texto"].rstrip()
    ya_tiene = any(final.endswith(x) for x in PUENTES_BUCLE)
    if BUCLE and not ya_tiene and not gancho.startswith("¿"):  # "Y es que ¿y si...?" no suena bien
        limpias[-1]["texto"] = f"{final} {rng.choice(PUENTES_BUCLE)}"

    palabras = sum(len(e["texto"].split()) for e in limpias)
    if palabras > 125:
        print(f"   [!] Guion largo ({palabras} palabras): el vídeo durará más de ~40 s.")

    return {
        "personaje": personaje,
        "universo": universo,
        "tematica": plan.get("tematica") or tematica_de(personaje),
        "titulo_youtube": titulo[:100],
        "titulo_pantalla": recortar(rotulo, 70),
        "descripcion_youtube": sin_asteriscos(datos.get("descripcion_youtube")).replace("<", "").replace(">", "")[:900],
        "fuente": recortar(sin_asteriscos(datos.get("fuente")), 120),
        "resumen": recortar(sin_asteriscos(datos.get("resumen")), 220),
        "escenas": limpias,
    }


def etiqueta_plan(plan):
    if not plan.get("personaje"):
        return "personaje de nicho (lo elige la IA)"
    texto = f"{plan['personaje']} · {plan['formato']}" + (" · 🎮" if plan.get("tematica") == "videojuegos" else "")
    if plan.get("rival"):
        texto += f" vs {plan['rival']}"
    if plan.get("secuela_de"):
        texto += f" · Parte {plan['parte']}"
    if plan.get("exploracion"):
        texto += " · exploración"
    return texto


def _numeros(texto):
    """Cifras de un texto sin separadores: '1.500', '1,500' y '1 500' -> '1500'; '81 million' -> '81'.
    (Groq escribe los miles con espacio, como en español: sin esto '9 860' se leía como '9' y '860'.)"""
    cifras = re.findall(r"\d{1,3}(?:[   .,]\d{3})+(?!\d)|\d[\d.,]*\d|\d", str(texto or ""))
    return {re.sub(r"[   .,]", "", n).lstrip("0") or "0" for n in cifras}


def cifras_inventadas(datos, contexto, plan):
    """Números del guion que no aparecen en los DATOS de Wikipedia. gpt-oss se inventa ventas, años y récords
    aunque se le prohíba (comprobado con Master Chief: '81 millones', '100 mil visitantes'...)."""
    if not contexto:
        return []
    tema = datos.get("personaje") or ""
    permitidos = _numeros(contexto) | _numeros(tema) | _numeros(plan.get("parte"))
    if tema in JUEGOS:
        permitidos |= _numeros(JUEGOS[tema][0]) | _numeros(JUEGOS[tema][3])
    malas = {}
    for t in [e["texto"] for e in datos["escenas"]]:
        for n in _numeros(sin_asteriscos(t)) - permitidos:
            malas.setdefault(n, recortar(sin_asteriscos(t), 70))
    # En los títulos, un número pequeño es una cuenta ("5 secretos de..."), no un dato que comprobar
    for t in (datos.get("titulo_youtube"), datos.get("titulo_pantalla")):
        for n in _numeros(sin_asteriscos(t)) - permitidos:
            if not (n.isdigit() and int(n) <= 10):
                malas.setdefault(n, recortar(sin_asteriscos(t), 70))
    return [f"{n} («{frase}»)" for n, frase in sorted(malas.items())]


_NOMBRE_PROPIO = re.compile(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+)\s+([A-ZÁÉÍÓÚ][a-záéíóúñ]+)\b")


TITULOS_TRADUCIDOS = {"capitan", "capitana", "princesa", "principe", "doctor", "doctora", "senor", "senora", "rey",
                      "reina", "mister", "miss", "sir", "lord", "lady", "general", "coronel", "sargento", "agente",
                      "profesor", "profesora", "hermano", "hermana", "tio", "tia", "don", "dona", "san", "santa",
                      # lugares que se traducen: "Nueva York" por "New York" no es un nombre mal copiado
                      "nueva", "nuevo", "gran", "isla", "islas", "monte", "puerto", "cabo", "lago", "rio", "ciudad",
                      "costa", "bahia", "norte", "sur", "oeste", "torre", "estrella", "planeta", "imperio"}


ARTICULOS_EN = {"the", "a", "an", "in", "on", "at", "of", "and", "but", "however", "after", "when", "while",
                "during", "this", "that", "his", "her", "its", "their", "both", "some"}


ARTICULOS_ES = {"el", "la", "los", "las", "un", "una", "del", "al", "en", "con", "por", "para", "pero", "cuando",
                "tras", "este", "esta", "ese", "esa", "sus", "ambos"}


def nombres_cambiados(datos, contexto):
    """Nombre + apellido del guion cuyo apellido sí está en los DATOS pero con otro nombre:
    'Hideo Miyazaki' cuando Wikipedia dice 'Hidetaka Miyazaki' (gpt-oss lo hacía a menudo)."""
    if not contexto:
        return []
    en_datos = defaultdict(set)
    for nombre, apellido in _NOMBRE_PROPIO.findall(contexto):
        en_datos[apellido].add(nombre)
    from difflib import SequenceMatcher
    errores = []
    for e in datos["escenas"]:
        for nombre, apellido in _NOMBRE_PROPIO.findall(sin_asteriscos(e["texto"])):
            # "The Carroll" o "However Ito" no son nombres: "El Carroll" es el artículo traducido, no un error
            reales = {r for r in en_datos.get(apellido, set()) if normalizar_texto(r) not in ARTICULOS_EN}
            if (not reales or nombre in reales or len(nombre) < 3 or normalizar_texto(nombre) in TITULOS_TRADUCIDOS
                    or normalizar_texto(nombre) in ARTICULOS_ES):
                continue
            # Parecido pero distinto = el mismo nombre mal copiado (Hideo/Hidetaka: 0,61). Muy distinto = otra cosa.
            # Traducciones como Princesa/Princess (0,88) se quedan por encima; Masashi/Masahiro (0,80) sí cuenta.
            parecido = max(SequenceMatcher(None, normalizar_texto(nombre), normalizar_texto(r)).ratio() for r in reales)
            if 0.4 <= parecido < 0.85:
                errores.append(f"{nombre} {apellido} (en los DATOS: {' / '.join(sorted(f'{r} {apellido}' for r in reales))})")
    return sorted(set(errores))


async def generar_guion(plan, videos, contexto=None):
    base = [
        {"role": "system", "content": PROMPT_SISTEMA_JUEGOS if plan.get("tematica") == "videojuegos" else PROMPT_SISTEMA},
        {"role": "user", "content": construir_prompt_usuario(plan, videos, contexto)},
    ]
    mensajes = base
    candidato = None  # (datos, escenas a quitar): mejor guion con 2 escenas intermedias sin respaldo
    for intento in range(1, INTENTOS_GUION + 1):
        print(f"\n🧠 GENERANDO GUION [{etiqueta_plan(plan)}] — intento {intento}/{INTENTOS_GUION}")
        try:
            respuesta = llamar_groq(mensajes)
            imprimir_uso(respuesta)
            contenido = respuesta.choices[0].message.content
            datos = normalizar_guion(extraer_json(contenido), plan)
            if datos:
                malas = cifras_inventadas(datos, contexto, plan)
                nombres = nombres_cambiados(datos, contexto)
                inventadas = [] if (malas or nombres) else escenas_inventadas(datos, contexto)
                if not malas and not nombres and not inventadas:
                    return datos
                avisos = []
                if malas:
                    print(f"   [!] Cifras que no están en Wikipedia: {', '.join(malas)}.")
                    avisos.append(f"Estas cifras NO aparecen en los DATOS, así que son inventadas: {', '.join(malas)}. "
                                  f"Quita esos datos o cámbialos por hechos que sí estén en los DATOS.")
                if nombres:
                    print(f"   [!] Nombres mal copiados: {'; '.join(nombres)}.")
                    avisos.append(f"Estos nombres están mal copiados: {'; '.join(nombres)}. Usa el nombre exacto de los DATOS.")
                if inventadas:
                    detalle = "; ".join(f"escena {n}: {m}" for n, m in inventadas)
                    print(f"   [!] Escenas que no están en Wikipedia: {detalle}.")
                    # Las escenas intermedias sin respaldo se pueden quitar; el gancho y la pregunta final, no.
                    # Reescribir no siempre mejora (Carnage, 8-nov: 1 escena mala → la reescritura salió peor).
                    quitables = sorted({n for n, _ in inventadas if 1 < n < len(datos["escenas"])})
                    if len(quitables) == len(inventadas) == 1:
                        return quitar_escenas(datos, quitables)
                    if len(quitables) == len(inventadas) == 2 and candidato is None:
                        candidato = (datos, quitables)
                    avisos.append(f"Estas escenas cuentan hechos que NO están en los DATOS ({detalle}). Cámbialas por "
                                  f"hechos que sí aparezcan en los DATOS, aunque sean menos impactantes (si hace falta, "
                                  f"cambia el enfoque), o por una reflexión breve sin hechos nuevos. Deja como están "
                                  f"las escenas que no te señalo.")
                    await asyncio.sleep(20)  # que se recupere el límite de tokens por minuto de Groq
                mensajes = base + [
                    {"role": "assistant", "content": contenido},
                    {"role": "user", "content": " ".join(avisos) + " Reescribe el guion completo. Mismo JSON."},
                ]
                continue
            print("   [!] El guion llegó incompleto; reintentando.")
        except Exception as e:
            print(f"   [!] Error en la llamada de guion: {str(e)[:300]}")
            await asyncio.sleep(3 * intento)
    if candidato:  # ningún intento quedó limpio: el mejor, sin sus 2 escenas dudosas (4 escenas comprobadas)
        return quitar_escenas(*candidato)
    print("   [!] Ningún guion pasó la comprobación de datos: no se publica nada inventado.")
    return None


def quitar_escenas(datos, numeros):
    """Quita escenas intermedias (números desde 1) que el verificador no encontró en Wikipedia."""
    for n in sorted(numeros, reverse=True):
        datos["escenas"].pop(n - 1)
    print(f"   ✂️ Quito {'la escena' if len(numeros) == 1 else 'las escenas'} {', '.join(map(str, numeros))}: "
          f"el resto está comprobado en Wikipedia.")
    return datos


# ============================================================
# IMÁGENES
# ============================================================

BUENAS = ["official", "artwork", "illustration", "comic art", "comic", "poster", "promotional", "promo",
          "movie still", "film still", "scene", "concept art", "character art", "screencap", "wallpaper",
          "cover", "panel"]
BANCOS_IMAGENES = ["shutterstock", "istockphoto", "istock", "alamy", "dreamstime", "depositphotos", "123rf",
                   "gettyimages", "stock adobe", "adobestock", "bigstockphoto", "canstockphoto", "vecteezy", "freepik"]
MALAS = ["phone", "smartphone", "screenshot", "screen shot", "comic store", "comic shop", "shelf", "shelves",
         "person holding", "holding comic", "bookstore", "store", "shopping", "advertisement", "advertising",
         "banner", "tracking", "restaurant", "hotel", "football", "soccer", "basketball", "hockey", "calendar",
         "schedule", "weather", "cosplay", "toy", "funko", "lego", "action figure", "figurine", "statue",
         "t shirt", "shirt", "merch", "costume", "mug", "energy drink", "drink", "beverage", "bottle", "packaging",
         "product", "ebay", "etsy", "amazon", "walmart", "for sale", "price", "sticker", "poster print",
         "character sheet", "dnd", "louis vuitton", "handbag", "fashion", "template", "printable", "coloring"]
BUENAS_JUEGOS = ["official", "artwork", "key art", "concept art", "render", "screenshot", "gameplay", "wallpaper",
                 "cover art", "box art", "poster", "promotional", "trailer", "video game", "game", "character art"]
# En videojuegos las capturas del juego son justo lo que queremos: no se penalizan
MALAS_JUEGOS = [m for m in MALAS if m not in ("screenshot", "screen shot")]
PALABRAS_VACIAS_BUSQUEDA = {"the", "and", "with", "from", "comic", "comics", "art", "artwork", "panel", "cover",
                            "movie", "still", "scene", "official", "character", "versus", "image"}


def imagen_valida(ruta):
    try:
        with Image.open(ruta) as img:
            img.load()
            if img.width < 250 or img.height < 250 or img.width * img.height < 100000:
                return False
        return True
    except Exception:
        return False


def hash_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        img.thumbnail((64, 64))
        return hashlib.sha256(img.tobytes()).hexdigest()
    except Exception:
        return None


def calcular_bordes(img):
    try:
        gris = img.convert("L").resize((120, 120))
        datos = list(gris.filter(ImageFilter.FIND_EDGES).getdata())
        return sum(datos) / len(datos) if datos else 0
    except Exception:
        return 0


def porcentaje_negro(img):
    try:
        datos = list(img.resize((80, 80)).convert("RGB").getdata())
        if not datos:
            return 0
        return sum(1 for r, g, b in datos if (0.299 * r + 0.587 * g + 0.114 * b) < 22) / len(datos)
    except Exception:
        return 0


def recorte_inteligente(img, objetivo_ancho=FUENTE_W, objetivo_alto=FUENTE_H):
    ancho, alto = img.size
    ratio_objetivo = objetivo_ancho / objetivo_alto
    ratio_actual = ancho / alto

    if ratio_actual > 1.6:
        fondo = img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        fondo = fondo.filter(ImageFilter.GaussianBlur(radius=25)).convert("RGBA")
        fondo.alpha_composite(Image.new("RGBA", fondo.size, (0, 0, 0, 150)))
        fondo = fondo.convert("RGB")
        nuevo_h_orig = int(objetivo_ancho / ratio_actual)
        img_redim = img.resize((objetivo_ancho, nuevo_h_orig), Image.Resampling.LANCZOS)
        fondo.paste(img_redim, (0, (objetivo_alto - nuevo_h_orig) // 2))
        return fondo

    if ratio_actual <= ratio_objetivo:
        nuevo_alto = int(ancho / ratio_objetivo)
        if nuevo_alto >= alto:
            return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        mejor, mejor_score = None, -999999
        for y in [0, int((alto - nuevo_alto) * 0.15), int((alto - nuevo_alto) * 0.30)]:
            recorte = img.crop((0, y, ancho, y + nuevo_alto))
            score = calcular_bordes(recorte) - (porcentaje_negro(recorte) * 60)
            if score > mejor_score:
                mejor_score, mejor = score, recorte
        if mejor is None:
            mejor = img.crop((0, 0, ancho, nuevo_alto))
        return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    nuevo_ancho = int(alto * ratio_objetivo)
    if nuevo_ancho >= ancho:
        return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    margen = ancho - nuevo_ancho
    pasos = 10
    mejor, mejor_score = None, -999999
    for i in range(pasos + 1):
        x = int((margen / pasos) * i)
        recorte = img.crop((x, 0, x + nuevo_ancho, alto))
        mitad_y = alto // 2
        edges_top = calcular_bordes(recorte.crop((0, 0, nuevo_ancho, mitad_y)))
        edges_bottom = calcular_bordes(recorte.crop((0, mitad_y, nuevo_ancho, alto)))
        score_base = (edges_top * 2.0) + (edges_bottom * 0.5) - (porcentaje_negro(recorte) * 60)
        distancia = abs(x + (nuevo_ancho / 2) - ancho / 2) / (ancho / 2)
        score_final = score_base * (1.0 - (distancia ** 2) * 0.4)
        if (edges_top + edges_bottom) < 5:
            score_final -= 50
        if score_final > mejor_score:
            mejor_score, mejor = score_final, recorte

    if mejor is None:
        mejor = img.crop((margen // 2, 0, margen // 2 + nuevo_ancho, alto))
    return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)


def saturacion_media(ruta):
    """0 = blanco y negro, ~0.5 = portada muy colorida."""
    try:
        with Image.open(ruta) as img:
            s = img.convert("RGB").resize((64, 64)).convert("HSV").getchannel("S")
            return sum(s.getdata()) / (64 * 64 * 255)
    except Exception:
        return 1.0


def preparar_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        if img.width < 250 or img.height < 250:
            return False
        recorte_inteligente(img).save(ruta, "JPEG", quality=92)
        return True
    except Exception:
        return False


# Nombres de personajes que también son palabras corrientes en inglés: no sirven para detectar "otro personaje"
NOMBRES_COMUNES = {"storm", "vision", "cable", "rogue", "raven", "robin", "falcon", "bane", "flash", "the flash",
                   "sentry", "nebula", "legion", "nightmare", "rhino", "sandman", "deadman", "chemo", "parallax",
                   "ragman", "arcade", "proteus", "blade", "groot", "la cosa", "la mole", "the thing", "penguin",
                   "joker", "riddler", "catwoman", "supergirl", "cyborg", "lobo", "drax", "hela", "loki", "thor"}


@lru_cache(maxsize=1)
def nombres_personajes():
    nombres = {normalizar_texto(n) for c, info in PERSONAJES.items() for n in (c, info[2]) if n}
    nombres |= {normalizar_texto(n) for n in NICHO}
    return {n for n in nombres if len(n) >= 5 and n not in NOMBRES_COMUNES}


def puntuacion_imagen(resultado, personaje, consulta, tematica="comics"):
    texto = normalizar_texto(" ".join(str(resultado.get(c, "")) for c in ["title", "url", "source", "image"]))
    con_espacios = f" {texto} "
    nombres = {normalizar_texto(personaje), normalizar_texto(nombre_es(personaje))}
    if personaje in JUEGOS:
        nombres.add(normalizar_texto(JUEGOS[personaje][0]))  # la franquicia también identifica la imagen
    nombres.discard("")
    buenas, malas = (BUENAS_JUEGOS, MALAS_JUEGOS) if tematica == "videojuegos" else (BUENAS, MALAS)
    score = 65 if any(n and n in texto for n in nombres) else 0

    # Coincidencias con la búsqueda concreta (así también puntúan las imágenes del rival o de la escena)
    palabras_nombre = {w for n in nombres for w in n.split()}
    claves = {w for w in normalizar_texto(consulta).split()
              if len(w) >= 3 and w not in PALABRAS_VACIAS_BUSQUEDA and w not in palabras_nombre}
    score += min(36, 12 * sum(1 for w in claves if f" {w} " in con_espacios))

    score += 7 * sum(1 for p in buenas if p in texto)
    score -= 30 * sum(1 for p in malas if f" {p} " in con_espacios)
    if tematica != "videojuegos":
        # Sale otro personaje que no está en la búsqueda (la boda de Mystique en un vídeo de Spider-Man): mala señal
        buscado = f" {normalizar_texto(consulta)} {' '.join(nombres)} "
        if any(f" {n} " in con_espacios and f" {n} " not in buscado for n in nombres_personajes()):
            score -= 35
    if any(f" {p} " in con_espacios for p in BANCOS_IMAGENES):
        score -= 100  # fotos de stock: marca de agua y casi nunca son de cómic
    try:
        w, h = int(resultado.get("width") or 0), int(resultado.get("height") or 0)
        if w and h:
            if h >= 1000:
                score += 8
            if max(w, h) < 500:
                score -= 20
            if h > w:
                score += 5
    except (TypeError, ValueError):
        pass
    return score


def consultas_juego(personaje, c, es_apertura):
    p = limpiar_texto(personaje)
    franquicia = JUEGOS[personaje][0] if personaje in JUEGOS else ""
    # Nombres cortos ("Link", "Ellie", "Doom") se confunden con otras cosas: siempre con su saga
    p_busqueda = p if normalizar_texto(franquicia) in normalizar_texto(p) else f"{p} {franquicia}".strip()
    if es_apertura:
        lista = [f"{c} official art" if c else None, f'"{p_busqueda}" official artwork', c, f'"{p_busqueda}" key art']
    else:
        lista = [c, f"{c} game" if c else None, f'"{p_busqueda}" {c}' if c and normalizar_texto(p) not in normalizar_texto(c) else None,
                 f"{c} screenshot" if c else None, f'"{p_busqueda}" artwork']
    return [q for q in lista if q]


def crear_consultas_busqueda(personaje, consulta, es_apertura, tematica="comics"):
    p = limpiar_texto(personaje)
    p_busqueda = f"{p} comic superhero" if es_personaje_ambiguo(p) else p
    c = limpiar_texto(consulta)
    lista = []
    if tematica == "videojuegos":
        lista = consultas_juego(personaje, c, es_apertura)
    elif es_apertura:
        # El primer fotograma decide si la gente desliza: portadas de cómic = imagen potente y fiel al personaje
        if c:
            lista.append(re.sub(r"(?i)\s+comics?(\s+(art|panel|cover))?$", "", c) + " comic cover")
        lista += [f'"{p_busqueda}" comic cover', c, f'"{p_busqueda}" official character art',
                  f'"{p_busqueda}" comic character art']
    elif c:
        lista += [c, f"{c} comic art"]
        if normalizar_texto(p) not in normalizar_texto(c):
            lista.append(f'"{p}" {c}')
    if not es_apertura and tematica != "videojuegos":
        if c:
            lista.append(f"{c} movie still")
        lista.append(f'"{p_busqueda}" character artwork')

    resultado, vistas = [], set()
    for q in lista:
        clave = normalizar_texto(q)
        if clave and clave not in vistas:
            vistas.add(clave)
            resultado.append(q)
    return resultado


_cache_busquedas = {}


async def buscar_imagen_dinamica(personaje, consulta, ruta_destino, hashes_usados, urls_usadas, es_apertura=False,
                                 tematica="comics"):
    print(f"   🔎 Imagen: {recortar(consulta, 60)}")
    # Antes 15 fuera del gancho: pasaban fotos de stock sin el personaje ni la escena (una mujer con chaqueta en un
    # vídeo de Spider-Man). Con 30 hace falta el nombre o varias palabras de la búsqueda; si no, IA o reutilizar.
    minimo_score = 45 if es_apertura else 30
    candidatos, vistas = [], set()
    try:
        buscador = DDGS()
    except Exception as e:
        print(f"   [!] DDGS no disponible: {e}")
        return False

    for q in crear_consultas_busqueda(personaje, consulta, es_apertura, tematica):
        if q in _cache_busquedas:
            resultados = _cache_busquedas[q]
        else:
            try:
                await asyncio.sleep(0.6)
                try:
                    resultados = list(buscador.images(q, region="us-en", safesearch="moderate", max_results=25, backend="bing"))
                except TypeError:
                    resultados = list(buscador.images(q, max_results=25))
            except Exception:
                continue
            _cache_busquedas[q] = resultados
        for r in resultados:
            url = r.get("image")
            if url and url not in urls_usadas and url not in vistas:
                vistas.add(url)
                candidatos.append((puntuacion_imagen(r, personaje, consulta, tematica), r))
        if sum(1 for s, _ in candidatos if s >= minimo_score) >= 12:
            break  # ya hay donde elegir: no gastamos más búsquedas (y evitamos bloqueos)

    candidatos.sort(key=lambda item: item[0], reverse=True)
    for probados, (score, r) in enumerate(candidatos):
        if score < minimo_score or probados >= 25:
            break
        url = r.get("image")
        try:
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10, allow_redirects=True)
            if respuesta.status_code != 200 or len(respuesta.content) < 7000:
                continue
            if "text/html" in respuesta.headers.get("Content-Type", "").lower():
                continue
            with open(ruta_destino, "wb") as f:
                f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino):
                continue
            if es_apertura and saturacion_media(ruta_destino) < 0.15:
                continue  # bocetos en blanco y negro: en el primer fotograma no frenan el scroll
            hash_actual = hash_imagen(ruta_destino)
            if not hash_actual or hash_actual in hashes_usados:
                continue
            hashes_usados.add(hash_actual)
            urls_usadas.add(url)
            print(f"   ✅ Imagen aceptada (score {score})")
            return True
        except Exception:
            continue
    return False


async def generar_imagen_ia(personaje, consulta, ruta_destino, hashes_usados, tematica="comics"):
    if tematica == "videojuegos":
        saga = JUEGOS[personaje][0] if personaje in JUEGOS else "video game"
        prompts = [
            f"{limpiar_texto(consulta)}, {personaje}, {saga}, video game key art, cinematic lighting, highly detailed, vertical composition",
            f"{personaje} {saga} video game official art, high quality",
        ]
    else:
        prompts = [
            f"{limpiar_texto(consulta)}, {personaje}, dramatic comic book art, cinematic lighting, highly detailed, vertical composition",
            f"{personaje} comic book panel, marvel dc style, high quality",
        ]
    for intento, prompt in enumerate(prompts, start=1):
        try:
            print(f"   [IA] Generando imagen (intento {intento}/{len(prompts)})")
            url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
                   + f"?width={FUENTE_W}&height={FUENTE_H}&nologo=true&model=flux&seed={rng.randint(1, 999999)}")
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=40)
            if respuesta.status_code != 200 or len(respuesta.content) < 10000:
                continue
            with open(ruta_destino, "wb") as f:
                f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino):
                continue
            hash_actual = hash_imagen(ruta_destino)
            if hash_actual and hash_actual not in hashes_usados:
                hashes_usados.add(hash_actual)
                print("   ✅ Imagen IA aceptada.")
                return True
        except Exception:
            await asyncio.sleep(2)
    return False


def reutilizar_imagen(previas, ruta_destino):
    """Mejor repetir una imagen buena del vídeo (con otro movimiento de cámara) que poner un cartel."""
    if not previas:
        return False
    try:
        Image.open(rng.choice(previas)).convert("RGB").save(ruta_destino, "JPEG", quality=92)
        print("   ♻️ Reutilizando una imagen anterior del vídeo.")
        return True
    except Exception:
        return False


def generar_imagen_emergencia(personaje, ruta_destino):
    try:
        img = Image.new("RGB", (FUENTE_W, FUENTE_H), color=(20, 24, 30))
        draw = ImageDraw.Draw(img)
        font = fuente(100)
        y = FUENTE_H // 2 - 160
        for linea in f"ARCHIVOS\nSECRETOS:\n{personaje.upper()}".split("\n"):
            w = draw.textbbox((0, 0), linea, font=font)[2]
            draw.text(((FUENTE_W - w) / 2, y), linea, font=font, fill=(80, 90, 100))
            y += 125
        img.save(ruta_destino, "JPEG", quality=90)
    except Exception:
        Image.new("RGB", (FUENTE_W, FUENTE_H), color=(0, 0, 0)).save(ruta_destino, "JPEG")
    return True


# ============================================================
# SUBTÍTULOS DINÁMICOS DE 1-2 PALABRAS Y RÓTULO SUPERIOR
# ============================================================

AMARILLO, BLANCO = "#FFEA00", "#FFFFFF"
# Subtítulos karaoke: la palabra que se está diciendo lleva una caja de color detrás
KARAOKE = True
COLOR_CAJA_KARAOKE = "#FF1F4B"
# Golpes visuales en las palabras clave (*palabra*): zoom rápido + temblor + destello
GOLPES = True
DUR_GOLPE, ZOOM_GOLPE, TEMBLOR_GOLPE, DESTELLO_GOLPE = 0.28, 0.09, 14, 0.35
SEPARACION_GOLPES, MAX_GOLPES_ESCENA = 1.2, 3
# Onomatopeyas de cómic (¡BOOM!, ¡ZAS!...) con líneas de velocidad en el primer golpe de algunas escenas.
# Nunca en el gancho (ahí manda el titular) ni en la pregunta final.
ONOMATOPEYAS = True
PROB_ONOMATOPEYA = 0.45
PALABRAS_ONOMATOPEYA = ["¡BOOM!", "¡ZAS!", "¡POW!", "¡CRACK!", "¡BAM!", "¡WHAM!", "¡KABOOM!", "¡PUM!"]
PALABRAS_ONOMATOPEYA_JUEGOS = ["¡K.O.!", "¡COMBO!", "¡CRÍTICO!", "¡BOOM!", "¡PUM!", "¡WOW!"]
DUR_ONOMATOPEYA, DUR_LINEAS = 0.65, 0.3
ZONA_ONOMATOPEYA = (200, 470, 470, 620)   # dónde cae su centro (x mín, x máx, y mín, y máx): sobre los subtítulos
FUENTE_COMIC = os.path.join(BASE_DIR, "fuentes", "Bangers-Regular.ttf")   # licencia OFL (fuentes/OFL_Bangers.txt)
# Mascota del canal: un pingüino gamer (tupé de punta, auriculares y sudadera con rayo), en una
# burbuja de hielo arriba a la derecha (lejos de los botones de YouTube). Entra con un rebote justo al acabar el gancho
# (cuando más gente se va), mueve la boca con la voz, parpadea, se sorprende y da un saltito en cada golpe y pone
# ojos felices en la pregunta final. Capas en mascota/*.png (se dibujan con crear_mascota.py).
MASCOTA = True
MASCOTA_DIAMETRO = 200
MASCOTA_POS = (ANCHO - MASCOTA_DIAMETRO - 26, 128)
# Tamaño de la mascota dentro de la burbuja y cuánto baja (igual que ESCALA_EN_BURBUJA/Y_EN_BURBUJA de crear_mascota.py)
ESCALA_MASCOTA, Y_MASCOTA = 1.0, 0.07
ESTADOS_OJOS_MASCOTA = ("normal", "cerrados", "sorpresa", "felices")

RUTAS_FUENTES = [
    os.path.join(BASE_DIR, "fuentes", "Anton-Regular.ttf"),   # incluida en el repo (estilo Impact, licencia OFL)
    "impact.ttf",
    "C:/Windows/Fonts/impact.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


@lru_cache(maxsize=1)
def ruta_fuente():
    for ruta in RUTAS_FUENTES:
        try:
            ImageFont.truetype(ruta, 20)
            return ruta
        except Exception:
            continue
    return None


@lru_cache(maxsize=128)
def fuente(tamano):
    ruta = ruta_fuente()
    if ruta:
        return ImageFont.truetype(ruta, tamano)
    try:
        return ImageFont.load_default(tamano)
    except TypeError:
        return ImageFont.load_default()


def dividir_en_chunks_dinamicos(texto):
    palabras = texto.split()
    if not palabras:
        return [texto]

    conectores_cortos = {
        "el", "la", "los", "las", "un", "una", "unos", "unas",
        "de", "del", "al", "a", "en", "con", "por", "para", "sin",
        "su", "sus", "mi", "tu", "se", "le", "les", "lo", "me", "te", "nos",
        "no", "ni", "sí", "si", "que", "qué", "y", "e", "o", "u",
        "pero", "como", "más", "muy", "tan", "ya", "fue", "era", "son", "es",
    }

    chunks, i, n = [], 0, len(palabras)
    while i < n:
        p_actual = palabras[i]
        limpia_actual = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p_actual).lower()
        if i == n - 1:
            chunks.append(p_actual)
            break
        p_sig = palabras[i + 1]
        limpia_sig = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p_sig).lower()

        if ("*" in p_actual or len(limpia_actual) >= 8) and limpia_actual not in conectores_cortos:
            chunks.append(p_actual)
            i += 1
        elif limpia_actual in conectores_cortos:
            chunks.append(f"{p_actual} {p_sig}")
            i += 2
        elif "*" in p_sig or len(limpia_sig) >= 9:
            chunks.append(p_actual)
            i += 1
        else:
            chunks.append(f"{p_actual} {p_sig}")
            i += 2
    return chunks or [texto]


def cargar_fuente(texto, max_width=570, es_apertura=False):
    draw = ImageDraw.Draw(Image.new("RGB", (ANCHO, 200)))
    texto_mayus = texto.upper()
    palabras_sueltas = texto_mayus.split() or [texto_mayus]
    for tamano in range(92 if es_apertura else 80, 36, -2):
        font = fuente(tamano)
        bbox_total = draw.textbbox((0, 0), texto_mayus, font=font, stroke_width=6)
        if bbox_total[2] - bbox_total[0] > max_width:
            continue
        if all((draw.textbbox((0, 0), p, font=font, stroke_width=6)[2]) <= max_width for p in palabras_sueltas):
            return font
    return fuente(36)


def crear_subtitulo_rich_text(texto_crudo, indice, es_apertura=False, activa=None):
    """Dibuja el subtítulo. 'activa' = índice de la palabra que se está diciendo (karaoke): lleva caja detrás.
    La maquetación no depende de 'activa', así que las palabras no se mueven al cambiar de una a otra."""
    max_ancho_seguro = 570
    font = cargar_fuente(texto_crudo.replace("*", ""), max_width=max_ancho_seguro, es_apertura=es_apertura)
    tokens = [{"text": w.replace("*", "").upper(), "color": AMARILLO if "*" in w else BLANCO}
              for w in texto_crudo.split() if w.replace("*", "")]

    img = Image.new("RGBA", (ANCHO, 350), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    space_width = draw.textlength(" ", font=font)

    lines, current_line, current_w = [], [], 0
    for t in tokens:
        w = draw.textlength(t["text"], font=font)
        if current_w + w <= max_ancho_seguro or not current_line:
            current_line.append(t)
            current_w += w + space_width
        else:
            lines.append(current_line)
            current_line, current_w = [t], w + space_width
    if current_line:
        lines.append(current_line)

    alturas = []
    for line in lines:
        bbox = draw.textbbox((0, 0), " ".join(t["text"] for t in line), font=font, stroke_width=6)
        alturas.append(bbox[3] - bbox[1])
    y = (350 - (sum(alturas) + (len(lines) - 1) * 14)) // 2

    k = 0
    for i, line in enumerate(lines):
        x = (ANCHO - draw.textlength(" ".join(t["text"] for t in line), font=font)) / 2
        for t in line:
            if k == activa:
                x0, y0, x1, y1 = draw.textbbox((x, y), t["text"], font=font, stroke_width=6)
                draw.rounded_rectangle((x0 - 10, y0 - 6, x1 + 10, y1 + 6), radius=16, fill=COLOR_CAJA_KARAOKE)
            draw.text((x, y), t["text"], font=font, fill=t["color"], stroke_width=6, stroke_fill="black")
            x += draw.textlength(t["text"], font=font) + space_width
            k += 1
        y += alturas[i] + 14

    ruta = f"cache/subtitulo_{indice}.png"
    img.save(ruta)
    return ruta


def palabras_subtitulo(chunk):
    """Las mismas palabras (y en el mismo orden) que dibuja crear_subtitulo_rich_text."""
    return [w for w in chunk.split() if w.replace("*", "")]


def tiempos_palabras(palabras, t_inicio, t_dur, marcas):
    """Segundo (dentro de la escena) en que empieza cada palabra del subtítulo. Usa las marcas de Edge-TTS
    si cuadran con el número de palabras; si no (números, siglas...), reparte por longitud."""
    if not palabras:
        return []
    t_fin = t_inicio + t_dur
    dentro = [m["start"] for m in (marcas or []) if t_inicio - 0.05 <= m["start"] < t_fin - 0.02]
    if len(dentro) == len(palabras):
        return [t_inicio] + [max(t_inicio, x) for x in dentro[1:]]
    largos = [max(len(re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p)), 1) for p in palabras]
    inicios, acumulado = [], 0
    for largo in largos:
        inicios.append(t_inicio + t_dur * acumulado / sum(largos))
        acumulado += largo
    return inicios


def crear_clip_subtitulo(estados, duracion, dur_pop=0.12):
    """Subtítulo con efecto 'pop' al aparecer. 'estados' = ruta PNG o lista de (ruta PNG, segundo en que empieza),
    una por palabra activa (karaoke). Los fotogramas se precalculan para que el render no se frene."""
    if isinstance(estados, str):
        estados = [(estados, 0.0)]
    imagenes = [(Image.open(r).convert("RGBA"), t) for r, t in estados]
    finales = [(np.array(im.convert("RGB")), np.asarray(im.getchannel("A"), dtype=np.float32) / 255.0)
               for im, _ in imagenes]
    img = imagenes[0][0]
    w, h = img.size
    cache = {}

    def fotograma(t):
        if t >= dur_pop or (len(imagenes) > 1 and t >= imagenes[1][1]):
            k = max(j for j, (_, inicio) in enumerate(imagenes) if j == 0 or t >= inicio)
            return finales[k]
        escala = round(1.12 - (t / dur_pop) * 0.12, 3)
        if escala not in cache:
            nw, nh = int(w * escala), int(h * escala)
            grande = img.resize((nw, nh), Image.Resampling.BILINEAR)
            x0, y0 = (nw - w) // 2, (nh - h) // 2
            recorte = grande.crop((x0, y0, x0 + w, y0 + h))
            cache[escala] = (np.array(recorte.convert("RGB")),
                             np.asarray(recorte.getchannel("A"), dtype=np.float32) / 255.0)
        return cache[escala]

    clip = VideoClip(frame_function=lambda t: fotograma(t)[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma(t)[1], is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


def repartir_cortes(duracion, n, inicios_subtitulos, iman=0.35):
    """Divide la escena en n tramos iguales y pega cada corte al subtítulo más cercano (cortar justo cuando
    entra una palabra nueva se nota más rítmico). Devuelve [(inicio, fin), ...]."""
    cortes = []
    for k in range(1, n):
        t = duracion * k / n
        cerca = [x for x in inicios_subtitulos if abs(x - t) <= iman]
        cortes.append(min(cerca, key=lambda x: abs(x - t)) if cerca else t)
    bordes = [0.0] + cortes + [duracion]
    for k in range(1, len(bordes)):  # ningún tramo de menos de 0,6 s
        bordes[k] = min(max(bordes[k], bordes[k - 1] + 0.6), duracion)
    return [(a, b) for a, b in zip(bordes, bordes[1:]) if b - a > 0.05]


def filtrar_golpes(tiempos, duracion, es_apertura):
    """Como mucho MAX_GOLPES_ESCENA por escena y separados: si todo golpea, nada destaca."""
    elegidos = []
    for t in sorted(tiempos):
        if (es_apertura and t < 0.35) or t > duracion - 0.15:
            continue  # en la apertura ya suena el golpe inicial
        if elegidos and t - elegidos[-1] < SEPARACION_GOLPES:
            continue
        elegidos.append(t)
    return elegidos[:MAX_GOLPES_ESCENA]


def aplicar_golpes(clip, golpes):
    """Zoom de golpe que vuelve suave, temblor que se apaga y destello blanco breve en cada golpe.
    Fuera de los golpes devuelve el fotograma tal cual (no frena el render)."""
    def efecto(get_frame, t):
        frame = get_frame(t)
        pasados = [t - g for g in golpes if 0 <= t - g < DUR_GOLPE]
        if not pasados:
            return frame
        d = min(pasados)
        k = 1.0 - d / DUR_GOLPE                       # 1 justo en el golpe -> 0 al acabar
        h, w = frame.shape[:2]
        temblor = TEMBLOR_GOLPE * k
        zoom = 1.0 + ZOOM_GOLPE * k * k + 2.2 * temblor / w   # margen para que el temblor no deje bordes negros
        vw, vh = w / zoom, h / zoom
        n = int(t * FPS)
        x0 = min(max((w - vw) / 2 + temblor * np.sin(n * 2.7), 0), w - vw)
        y0 = min(max((h - vh) / 2 + temblor * np.cos(n * 1.9), 0), h - vh)
        salida = np.asarray(Image.fromarray(frame).transform((w, h), Image.Transform.EXTENT,
                                                             data=(x0, y0, x0 + vw, y0 + vh),
                                                             resample=Image.Resampling.BILINEAR))
        if d < 0.1:
            a = DESTELLO_GOLPE * (1 - d / 0.1)
            salida = (salida * (1 - a) + 255 * a).astype(np.uint8)
        return salida

    return clip.transform(efecto)


def crear_rotulo(texto, personaje, ruta="cache/rotulo.png"):
    """Titular fijo arriba (p. ej. '¿Y SI HULK PIERDE EL CONTROL?'): es lo primero que se ve al deslizar."""
    crudo = limpiar_texto(texto)
    if not crudo:
        return None
    hay_marcas = "*" in crudo
    nombre_tokens = {w for n in (personaje, nombre_es(personaje)) for w in normalizar_texto(n).split()
                     if w not in PALABRAS_GENERICAS}
    tokens = []
    for w in crudo.split():
        limpio = w.replace("*", "").upper()
        if not limpio:
            continue
        resaltar = ("*" in w) if hay_marcas else (normalizar_texto(w) in nombre_tokens)
        tokens.append((limpio, AMARILLO if resaltar else BLANCO))
    if not tokens:
        return None

    img = Image.new("RGBA", (ANCHO, ALTO_ROTULO), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    ancho_max = 600

    def repartir(font):
        espacio = draw.textlength(" ", font=font)
        lineas, actual, ancho_actual = [], [], 0.0
        for txt, color in tokens:
            w = draw.textlength(txt, font=font)
            if actual and ancho_actual + espacio + w > ancho_max:
                lineas.append(actual)
                actual, ancho_actual = [(txt, color)], w
            else:
                ancho_actual = w if not actual else ancho_actual + espacio + w
                actual.append((txt, color))
        if actual:
            lineas.append(actual)
        return lineas, espacio

    tamano = 66
    while True:
        font = fuente(tamano)
        lineas, espacio = repartir(font)
        anchos = [sum(draw.textlength(t, font=font) for t, _ in l) + espacio * (len(l) - 1) for l in lineas]
        if (len(lineas) <= 2 and max(anchos) <= ancho_max) or tamano <= 34:
            break
        tamano -= 2

    ascenso, descenso = font.getmetrics()
    alto_linea = ascenso + descenso
    interlinea = int(tamano * 0.08)
    pad_x, pad_y = 26, 14
    caja_w = int(max(anchos)) + 2 * pad_x
    caja_h = len(lineas) * alto_linea + (len(lineas) - 1) * interlinea + 2 * pad_y
    x0, y0 = (ANCHO - caja_w) // 2, max(0, (ALTO_ROTULO - caja_h) // 2)
    draw.rounded_rectangle((x0, y0, x0 + caja_w, y0 + caja_h), radius=24,
                           fill=(0, 0, 0, 190), outline=(255, 234, 0, 255), width=4)
    y = y0 + pad_y
    for linea, ancho_linea in zip(lineas, anchos):
        x = (ANCHO - ancho_linea) / 2
        for txt, color in linea:
            draw.text((x, y), txt, font=font, fill=color, stroke_width=3, stroke_fill="black")
            x += draw.textlength(txt, font=font) + espacio
        y += alto_linea + interlinea
    img.save(ruta)
    return ruta


# ============================================================
# COMPOSICIÓN VISUAL (CÁMARA DINÁMICA Y TRANSICIONES)
# ============================================================

MOVIMIENTOS = ["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "zoom_in_left", "zoom_in_right"]


def crear_clip_visual(ruta_imagen, duracion, aplicar_trans, movimiento=None):
    """Imagen con movimiento de cámara (zoom o paneo). Con aplicar_trans entra con un zoom que vuelve rápido:
    el corte se nota con fuerza y, a diferencia del deslizamiento de antes, nunca enseña bordes negros."""
    img = Image.open(ruta_imagen).convert("RGB")
    if img.size != (FUENTE_W, FUENTE_H):
        img = img.resize((FUENTE_W, FUENTE_H), Image.Resampling.LANCZOS)
    src_w, src_h = img.size
    tipo = movimiento or rng.choice(MOVIMIENTOS)
    intensidad = rng.uniform(0.12, 0.22)

    def frame_func(t):
        progreso = min(t / max(duracion, 0.1), 1.0)
        zoom, x_pct, y_pct = 1.0, 0.5, 0.5
        if tipo == "zoom_in":
            zoom = 1.0 + intensidad * progreso
        elif tipo == "zoom_out":
            zoom = (1.0 + intensidad) - intensidad * progreso
        elif tipo == "pan_left":
            zoom, x_pct = 1.0 + intensidad, 1.0 - progreso
        elif tipo == "pan_right":
            zoom, x_pct = 1.0 + intensidad, progreso
        elif tipo == "pan_up":
            zoom, y_pct = 1.0 + intensidad, 1.0 - progreso
        elif tipo == "pan_down":
            zoom, y_pct = 1.0 + intensidad, progreso
        elif tipo == "zoom_in_left":
            zoom, x_pct = 1.0 + intensidad * progreso, 0.2
        elif tipo == "zoom_in_right":
            zoom, x_pct = 1.0 + intensidad * progreso, 0.8
        if aplicar_trans and t < DUR_ZOOM_CORTE:
            zoom *= 1.0 + ZOOM_CORTE * (1.0 - t / DUR_ZOOM_CORTE) ** 2
        vw, vh = src_w / zoom, src_h / zoom
        x0, y0 = (src_w - vw) * x_pct, (src_h - vh) * y_pct
        return np.asarray(img.transform((ANCHO, ALTO), Image.Transform.EXTENT, data=(x0, y0, x0 + vw, y0 + vh),
                                        resample=Image.Resampling.BILINEAR))

    return VideoClip(frame_function=frame_func, duration=duracion)


# ============================================================
# EFECTOS DE CÓMIC (ONOMATOPEYAS) Y MASCOTA
# ============================================================

@lru_cache(maxsize=1)
def ruta_fuente_comic():
    try:
        ImageFont.truetype(FUENTE_COMIC, 20)
        return FUENTE_COMIC
    except Exception:
        return ruta_fuente()


def crear_onomatopeya(texto, ruta):
    """'¡BOOM!' de cómic: letras amarillas con contorno negro y sombra roja sobre un estallido blanco, algo girado."""
    ruta_font = ruta_fuente_comic()
    medida = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    tamano = 120
    while True:
        font = ImageFont.truetype(ruta_font, tamano) if ruta_font else fuente(tamano)
        x0, y0, x1, y1 = medida.textbbox((0, 0), texto, font=font, stroke_width=9)
        if x1 - x0 <= 320 or tamano <= 60:
            break
        tamano -= 6
    tw, th = x1 - x0, y1 - y0
    rx, ry = tw * 0.5 + 44, th * 0.5 + 56
    lado = int(2 * max(rx, ry) * 1.1 + 30)
    img = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = lado / 2
    puntas = 14
    estallido = []
    for k in range(puntas * 2):
        a = math.pi * k / puntas + rng.uniform(-0.06, 0.06)
        f = rng.uniform(0.96, 1.1) if k % 2 == 0 else rng.uniform(0.66, 0.74)
        estallido.append((c + rx * f * math.cos(a), c + ry * f * math.sin(a)))
    d.polygon(estallido, fill=(255, 255, 255, 255))
    d.line(estallido + [estallido[0]], fill=(0, 0, 0, 255), width=7, joint="curve")
    tx, ty = c - tw / 2 - x0, c - th / 2 - y0
    d.text((tx + 7, ty + 7), texto, font=font, fill=COLOR_CAJA_KARAOKE, stroke_width=9, stroke_fill=COLOR_CAJA_KARAOKE)
    d.text((tx, ty), texto, font=font, fill=AMARILLO, stroke_width=9, stroke_fill="black")
    img.rotate(rng.uniform(-12, 12), resample=Image.Resampling.BICUBIC, expand=True).save(ruta)
    return ruta


@lru_cache(maxsize=1)
def lineas_velocidad():
    """Líneas de velocidad radiales de cómic con el centro despejado (se dibujan una vez por vídeo)."""
    img = Image.new("RGBA", (ANCHO, ALTO), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = ANCHO / 2, ALTO * 0.45
    for k in range(64):
        a = 2 * math.pi * k / 64 + rng.uniform(-0.03, 0.03)
        r0, abertura = rng.uniform(330, 430), rng.uniform(0.008, 0.02)
        d.polygon([(cx + r0 * math.cos(a), cy + r0 * math.sin(a)),
                   (cx + 1500 * math.cos(a - abertura), cy + 1500 * math.sin(a - abertura)),
                   (cx + 1500 * math.cos(a + abertura), cy + 1500 * math.sin(a + abertura))], fill=(255, 255, 255, 150))
    return np.array(img.convert("RGB")), np.asarray(img.getchannel("A"), dtype=np.float32) / 255.0


def crear_clip_lineas(duracion):
    rgb, alfa = lineas_velocidad()
    clip = VideoClip(frame_function=lambda t: rgb, duration=duracion)
    mascara = VideoClip(frame_function=lambda t: alfa * max(0.0, 1.0 - t / duracion) ** 1.5,
                        is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


def crear_clip_pop(ruta, duracion, dur_pop=0.16, dur_salida=0.16):
    """Imagen que aparece creciendo con rebote, se queda y se desvanece al final. Fotogramas precalculados."""
    img = Image.open(ruta).convert("RGBA")
    w, h = img.size
    cache = {}

    def fotograma(t):
        x = min(1.0, t / dur_pop)
        e = 1.0 if x >= 1.0 else round(0.35 + 0.65 * x + 0.35 * math.sin(math.pi * x), 2)  # 0,35 → ~1,09 → 1
        if e not in cache:
            esc = img.resize((max(1, int(w * e)), max(1, int(h * e))), Image.Resampling.BILINEAR)
            if e >= 1.0:
                ox, oy = (esc.width - w) // 2, (esc.height - h) // 2
                lienzo = esc.crop((ox, oy, ox + w, oy + h))
            else:
                lienzo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                lienzo.alpha_composite(esc, ((w - esc.width) // 2, (h - esc.height) // 2))
            cache[e] = (np.array(lienzo.convert("RGB")), np.asarray(lienzo.getchannel("A"), dtype=np.float32) / 255.0)
        return cache[e]

    def opacidad(t):  # dur_salida = 0: se queda hasta el final sin desvanecerse
        return 1.0 if dur_salida <= 0 else min(1.0, max(0.0, (duracion - t) / dur_salida))

    clip = VideoClip(frame_function=lambda t: fotograma(t)[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma(t)[1] * opacidad(t), is_mask=True, duration=duracion)
    return clip.with_mask(mascara)


INSIGNIA_POS = (24, 150)   # arriba a la izquierda, frente a la mascota (que va a la derecha)


def crear_insignia_serie(serie, episodio, ruta="cache/insignia_serie.png"):
    """Etiqueta de la serie ('¿QUIÉN GANA? #12'): caja roja del canal, texto blanco y el número en amarillo."""
    nombre, numero = serie.upper(), f"#{episodio}"
    medida = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    for tamano in range(38, 20, -2):  # que no llegue a la burbuja de la mascota
        font = fuente(tamano)
        espacio = medida.textlength(" ", font=font)
        ancho = medida.textlength(nombre, font=font) + espacio + medida.textlength(numero, font=font)
        if ancho + 40 <= MASCOTA_POS[0] - INSIGNIA_POS[0] - 24:
            break
    ascenso, descenso = font.getmetrics()
    w, h = int(ancho + 40), ascenso + descenso + 18
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w + 4, h + 4), radius=h // 2, fill=COLOR_CAJA_KARAOKE, outline="black", width=4)
    x, y = 24, 4 + 9
    d.text((x, y), nombre, font=font, fill=BLANCO, stroke_width=2, stroke_fill="black")
    d.text((x + medida.textlength(nombre, font=font) + espacio, y), numero, font=font, fill=AMARILLO,
           stroke_width=2, stroke_fill="black")
    img.save(ruta)
    return ruta


@lru_cache(maxsize=1)
def sprites_mascota():
    """Capas de mascota/ (ojos x boca) ya combinadas a su tamaño final, más la burbuja. None si faltan los PNG."""
    carpeta = os.path.join(BASE_DIR, "mascota")

    def cargar(nombre):
        return Image.open(os.path.join(carpeta, nombre)).convert("RGBA")

    try:
        base, fondo, aro = cargar("base.png"), cargar("burbuja_fondo.png"), cargar("burbuja_aro.png")
        capas_ojos = {e: cargar(f"ojos_{e}.png") for e in ESTADOS_OJOS_MASCOTA}
        capas_boca = [cargar(f"boca_{n}.png") for n in range(4)]
    except Exception as e:
        print(f"   [!] Mascota desactivada: faltan sus imágenes ({e}). Créalas con: python crear_mascota.py")
        return None
    lado = int(MASCOTA_DIAMETRO * ESCALA_MASCOTA)
    poses = {}
    for e, ojos in capas_ojos.items():
        for n, boca in enumerate(capas_boca):
            img = base.copy()
            img.alpha_composite(ojos)
            img.alpha_composite(boca)
            poses[(e, n)] = img.resize((lado, lado), Image.Resampling.LANCZOS)
    d = (MASCOTA_DIAMETRO, MASCOTA_DIAMETRO)
    return poses, fondo.resize(d, Image.Resampling.LANCZOS), aro.resize(d, Image.Resampling.LANCZOS)


_cache_mascota = {}


def fotograma_mascota(sprites, ojos, boca, dy, escala):
    """Mascota dentro de la burbuja, desplazada dy píxeles (botecitos) y escalada (entrada). Se cachea: se repite mucho."""
    clave = (ojos, boca, dy, escala)
    if clave not in _cache_mascota:
        poses, fondo, aro = sprites
        d = fondo.width
        pose = poses[(ojos, boca)]
        x, y = (d - pose.width) // 2, int(d * Y_MASCOTA) + dy
        lienzo = fondo.copy()
        caja = (max(0, -x), max(0, -y), min(pose.width, d - x), min(pose.height, d - y))
        if caja[2] > caja[0] and caja[3] > caja[1]:
            lienzo.alpha_composite(pose.crop(caja), (max(0, x), max(0, y)))
        lienzo.putalpha(fondo.getchannel("A"))  # lo que asoma fuera de la burbuja no se ve
        lienzo.alpha_composite(aro)
        if escala != 1.0:
            nd = max(1, int(d * escala))
            esc = lienzo.resize((nd, nd), Image.Resampling.BILINEAR)
            if nd >= d:
                o = (nd - d) // 2
                lienzo = esc.crop((o, o, o + d, o + d))
            else:
                lienzo = Image.new("RGBA", (d, d), (0, 0, 0, 0))
                lienzo.alpha_composite(esc, ((d - nd) // 2, (d - nd) // 2))
        _cache_mascota[clave] = (np.array(lienzo.convert("RGB")), np.asarray(lienzo.getchannel("A"), dtype=np.uint8))
    return _cache_mascota[clave]


def crear_clip_mascota(duracion, envolvente, golpes, t_global, parpadeos, entrada=False, final=False):
    """Clip de la mascota para una escena: boca según el volumen de la voz (cambia cada 2 fotogramas, como en los
    dibujos animados), parpadeos, ojos de sorpresa y saltito en los golpes, ojos felices en la pregunta final."""
    sprites = sprites_mascota()
    if sprites is None:
        return None
    niveles = np.digitize(envolvente, [0.12, 0.38, 0.68])
    niveles = niveles[(np.arange(len(niveles)) // 2) * 2]

    def estado(t):
        k = min(len(niveles) - 1, max(0, int(t * FPS)))
        tg = t_global + t
        if any(0 <= t - g < 0.45 for g in golpes):
            ojos = "sorpresa"
        elif final and t > duracion - 1.3:
            ojos = "felices"
        elif any(0 <= tg - p < 0.13 for p in parpadeos):
            ojos = "cerrados"
        else:
            ojos = "normal"
        salto = max((math.sin(math.pi * (t - g) / 0.32) for g in golpes if 0 <= t - g < 0.32), default=0.0)
        dy = 3.0 * math.sin(2 * math.pi * 0.7 * tg) - 5.0 * float(envolvente[k]) - 12.0 * salto
        escala = 1.0
        if entrada and t < 0.3:
            x = t / 0.3
            escala = round(0.2 + 0.8 * x + 0.3 * math.sin(math.pi * x), 2)  # aparece con rebote
        return ojos, int(niveles[k]), int(round(dy / 2.0) * 2), escala

    clip = VideoClip(frame_function=lambda t: fotograma_mascota(sprites, *estado(t))[0], duration=duracion)
    mascara = VideoClip(frame_function=lambda t: fotograma_mascota(sprites, *estado(t))[1].astype(np.float32) / 255.0,
                        is_mask=True, duration=duracion)
    return clip.with_mask(mascara).with_position(MASCOTA_POS)


# ============================================================
# MÚSICA Y SFX
# ============================================================

EXTENSIONES_AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
CLAVES_WHOOSH = ("whoosh", "swoosh", "woosh", "swing", "swipe", "transition")


def listar_audios(carpeta):
    if not os.path.isdir(carpeta):
        return []
    return sorted(os.path.join(carpeta, n) for n in os.listdir(carpeta)
                  if os.path.isfile(os.path.join(carpeta, n)) and os.path.splitext(n)[1].lower() in EXTENSIONES_AUDIO)


def clasificar_sfx():
    impactos, whooshes = [], []
    for ruta in listar_audios("sfx_libre"):
        (whooshes if any(k in os.path.basename(ruta).lower() for k in CLAVES_WHOOSH) else impactos).append(ruta)
    return impactos, whooshes


def efecto_para_escena(i, duracion, impactos, whooshes):
    """Golpe en el gancho y un 'whoosh' suave en cada transición (marca el ritmo y retiene)."""
    try:
        if i == 0 and impactos:
            sfx = AudioFileClip(rng.choice(impactos))
            return sfx.subclipped(0, min(1.5, sfx.duration, duracion)).with_volume_scaled(0.38)
        if i > 0 and whooshes:
            sfx = AudioFileClip(rng.choice(whooshes))
            return sfx.subclipped(0, min(0.6, sfx.duration, duracion)).with_volume_scaled(0.22)
    except Exception:
        return None
    return None


def credito_musica(ruta):
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    titulo = nombre.split(" - ")[0].strip() or nombre
    if "kevin macleod" in nombre.lower():  # CC BY 4.0: la atribución es obligatoria
        return (f'🎵 "{titulo}" Kevin MacLeod (incompetech.com) · Licensed under Creative Commons: '
                f'By Attribution 4.0 License http://creativecommons.org/licenses/by/4.0/')
    return f"🎵 Música: {nombre}"


def preparar_musica(duracion):
    archivos = listar_audios("musica_libre")
    if not archivos:
        print("   ℹ️ No hay música en 'musica_libre/'. El vídeo irá sin música de fondo.")
        return None, None
    ruta = rng.choice(archivos)
    try:
        musica = AudioFileClip(ruta)
        if musica.duration > 45:
            musica = musica.subclipped(rng.uniform(15, min(35, musica.duration - 20)), musica.duration)
        if musica.duration < duracion:
            musica = concatenate_audioclips([musica] * (int(duracion // musica.duration) + 1))
        musica = musica.subclipped(0, duracion).with_volume_scaled(0.14)
        print(f"   🎵 Música: {os.path.basename(ruta)}")
        return musica, credito_musica(ruta)
    except Exception as e:
        print(f"   [!] Error con la música: {e}")
        return None, None


# ============================================================
# SUBIDA A YOUTUBE
# ============================================================

def pregunta_final(datos):
    preguntas = re.findall(r"¿[^¿?]+\?", sin_asteriscos(datos["escenas"][-1]["texto"]))
    return preguntas[-1] if preguntas else ""


def subir_a_youtube(youtube, ruta_video, datos, plan, credito=None):
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError:
        print("   [!] Faltan las librerías de YouTube.")
        return False, None

    personaje, universo = datos["personaje"], datos.get("universo") or "Marvel"
    es_juego = (datos.get("tematica") or tematica_de(personaje)) == "videojuegos"
    rival = plan.get("rival")
    hashtag = "#" + re.sub(r"[^0-9A-Za-zÁÉÍÓÚáéíóúÑñ]", "", nombre_es(personaje))
    pregunta = pregunta_final(datos)
    if es_juego:
        hashtag_saga = "#" + re.sub(r"[^0-9A-Za-zÁÉÍÓÚáéíóúÑñ]", "", universo)
        hashtags = f"#shorts #videojuegos #gaming {hashtag}" + (f" {hashtag_saga}" if hashtag_saga.lower() != hashtag.lower() else "")
    else:
        hashtags = f"#shorts #{universo.lower()} #comics {hashtag} #superheroes"
    descripcion = "\n\n".join(x for x in [
        datos.get("descripcion_youtube"),
        f"👉 {pregunta} ¡Te leo en comentarios!" if pregunta else "¿Qué opinas? ¡Te leo en comentarios!",
        (f"📺 Serie «{datos['serie']}» · episodio {datos['episodio']}. Suscríbete para no perderte el siguiente."
         if datos.get("serie") else None),
        f"Suscríbete a {NOMBRE_CANAL} para más secretos de cómics y videojuegos cada día.",
        credito,
        hashtags,
    ] if x)

    if es_juego:
        candidatos_tags = [personaje, nombre_es(personaje), universo, f"curiosidades de {nombre_es(personaje)}",
                           f"secretos de {universo}", "videojuegos", "gaming", "curiosidades de videojuegos",
                           "secretos de videojuegos", "videojuegos en español", NOMBRE_CANAL, "shorts"]
    else:
        candidatos_tags = [personaje, nombre_es(personaje), f"{personaje} comics", f"curiosidades de {nombre_es(personaje)}",
                           rival, f"{personaje} vs {rival}" if rival else None, universo, f"{universo} comics",
                           "comics en español", "superhéroes", "curiosidades de cómics", NOMBRE_CANAL, "shorts"]
    tags, total = [], 0
    for tag in candidatos_tags:
        if tag and tag not in tags and total + len(tag) + 2 <= 480:
            tags.append(tag)
            total += len(tag) + 2

    try:
        print(f"   [+] Subiendo a YouTube ({NOMBRE_CANAL})...")
        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": datos["titulo_youtube"][:100],
                    "description": descripcion[:4900],
                    "tags": tags,
                    "defaultLanguage": "es",
                    "defaultAudioLanguage": "es",
                    "categoryId": "20" if es_juego else "24",  # 20 = Videojuegos, 24 = Entretenimiento
                },
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
            },
            media_body=MediaFileUpload(ruta_video, chunksize=-1, resumable=True),
        )
        response = request.execute(num_retries=3)
        video_id = response.get("id")
        print("🎉 ¡PUBLICADO EN YOUTUBE!")
        print(f"https://youtube.com/shorts/{video_id}")
        return True, video_id
    except Exception as e:
        print(f"   [!] Error subiendo a YouTube: {e}")
        return False, None


# ============================================================
# MONTAJE DEL VÍDEO
# ============================================================

async def montar_video(datos):
    t0 = time.time()
    personaje, escenas = datos["personaje"], datos["escenas"]
    tematica = datos.get("tematica") or tematica_de(personaje)

    print("\n🎙️ Generando las voces (en paralelo)...")
    rutas_audio = [f"cache/audio_{i}.mp3" for i in range(len(escenas))]
    marcas_todas = await asyncio.gather(*[
        generar_voz_con_tiempos(limpiar_texto_para_voz(e["texto"]), ruta, velocidad_escena(i, len(escenas)))
        for i, (e, ruta) in enumerate(zip(escenas, rutas_audio))
    ])

    rotulo = crear_rotulo(datos.get("titulo_pantalla"), personaje) if MOSTRAR_ROTULO else None
    insignia = crear_insignia_serie(datos["serie"], datos["episodio"]) if datos.get("serie") else None
    impactos, whooshes = clasificar_sfx()
    clips, hashes_usados, urls_usadas, imagenes_buenas = [], set(), set(), []
    parpadeos, t_parpadeo = [], rng.uniform(1.5, 3.0)   # la mascota parpadea cada 2,4-5 s (tiempo de todo el vídeo)
    while t_parpadeo < 300:
        parpadeos.append(t_parpadeo)
        t_parpadeo += rng.uniform(2.4, 5.0)
    t_global = 0.0

    for i, escena in enumerate(escenas):
        es_apertura = i == 0
        es_ultima = i == len(escenas) - 1
        print(f"\n--- ESCENA {i + 1}/{len(escenas)} ---")
        voz, duracion, inicio_voz = cargar_voz(rutas_audio[i], marcas_todas[i], ultima=es_ultima)

        chunks = dividir_en_chunks_dinamicos(escena["texto"])
        tiempos = calcular_tiempos_subtitulos(chunks, marcas_todas[i], duracion)

        # Una imagen cada ~SEG_POR_IMAGEN. Las 2 primeras son obligatorias (búsqueda → IA → reutilizar);
        # las extra solo si la búsqueda encuentra algo nuevo: si no, ese tramo se funde con el anterior.
        consultas = escena["imagenes"]
        n_imgs = max(2, min(MAX_IMAGENES_ESCENA, round(duracion / SEG_POR_IMAGEN)))
        rutas_imgs = []
        for j in range(n_imgs):
            consulta = consultas[j % len(consultas)]
            ruta = f"cache/imagen_{i}_{j + 1}.jpg"
            ok = await buscar_imagen_dinamica(personaje, consulta, ruta, hashes_usados, urls_usadas, es_apertura, tematica)
            if j >= 2:
                if ok:
                    imagenes_buenas.append(ruta)
                    rutas_imgs.append(ruta)
                continue
            if not ok:
                ok = await generar_imagen_ia(personaje, consulta, ruta, hashes_usados, tematica)
            if ok:
                imagenes_buenas.append(ruta)
            elif not reutilizar_imagen(imagenes_buenas, ruta):
                generar_imagen_emergencia(personaje, ruta)
            rutas_imgs.append(ruta)

        tramos = repartir_cortes(duracion, len(rutas_imgs), [t for t, _ in tiempos])
        print(f"   🎞️ {len(tramos)} imágenes: cortes en {', '.join(f'{a:.1f}s' for a, _ in tramos[1:]) or '-'}")
        fondo = CompositeVideoClip([
            crear_clip_visual(ruta, b - a, aplicar_trans=(k == 0),
                              movimiento="zoom_in" if (es_apertura and k == 0) else None).with_start(a)
            for k, (ruta, (a, b)) in enumerate(zip(rutas_imgs, tramos))
        ], size=(ANCHO, ALTO), bg_color=(0, 0, 0)).with_duration(duracion)
        pos_y = 380 if es_apertura else 730
        subtitulos, golpes = [], []
        for n, (chunk, (t_inicio, t_dur)) in enumerate(zip(chunks, tiempos)):
            palabras = palabras_subtitulo(chunk)
            inicios = tiempos_palabras(palabras, t_inicio, t_dur, marcas_todas[i])
            if KARAOKE and palabras:
                estados = [(crear_subtitulo_rich_text(chunk, f"{i}_{n}_{k}", es_apertura, activa=k), inicio - t_inicio)
                           for k, inicio in enumerate(inicios)]
            else:
                estados = crear_subtitulo_rich_text(chunk, f"{i}_{n}", es_apertura)
            subtitulos.append(crear_clip_subtitulo(estados, t_dur).with_start(t_inicio).with_position(("center", pos_y)))
            golpes += [t for p, t in zip(palabras, inicios) if "*" in p]

        golpes = filtrar_golpes(golpes, duracion, es_apertura) if GOLPES else []
        if golpes:
            fondo = aplicar_golpes(fondo, golpes)
            print(f"   💥 Golpes en: {', '.join(f'{g:.1f}s' for g in golpes)}")

        # Los golpes solo mueven el fondo: subtítulos y rótulo quedan quietos y se leen bien
        elementos = [fondo]
        if rotulo and es_apertura:
            dur_rotulo = min(duracion, DURACION_ROTULO)
            elementos.append(ImageClip(rotulo).with_duration(dur_rotulo).with_position((0, Y_ROTULO))
                             .with_effects([vfx.CrossFadeOut(min(FUNDIDO_ROTULO, dur_rotulo / 2))]))

        if ONOMATOPEYAS and golpes and not (es_apertura or es_ultima) and rng.random() < PROB_ONOMATOPEYA:
            g = golpes[0]
            dur_ono = min(DUR_ONOMATOPEYA, duracion - g)
            if dur_ono > 0.3:
                palabras_ono = PALABRAS_ONOMATOPEYA_JUEGOS if tematica == "videojuegos" else PALABRAS_ONOMATOPEYA
                texto_ono = rng.choice(palabras_ono)
                clip_ono = crear_clip_pop(crear_onomatopeya(texto_ono, f"cache/onomatopeya_{i}.png"), dur_ono)
                cx = rng.uniform(ZONA_ONOMATOPEYA[0], ZONA_ONOMATOPEYA[1])
                cy = rng.uniform(ZONA_ONOMATOPEYA[2], ZONA_ONOMATOPEYA[3])
                elementos.append(crear_clip_lineas(min(DUR_LINEAS, dur_ono)).with_start(g))
                elementos.append(clip_ono.with_start(g).with_position((int(cx - clip_ono.w / 2), int(cy - clip_ono.h / 2))))
                print(f"   💬 {texto_ono} en {g:.1f}s")

        if MASCOTA and not es_apertura:  # entra al acabar el gancho
            envolvente = envolvente_voz(rutas_audio[i], inicio_voz, duracion)
            mascota = crear_clip_mascota(duracion, envolvente, golpes, t_global, parpadeos,
                                         entrada=(i == 1), final=es_ultima)
            if mascota is not None:
                elementos.append(mascota)

        if insignia and not es_apertura:  # la serie aparece con la mascota y se queda hasta el final
            clip_insignia = (crear_clip_pop(insignia, duracion, dur_salida=0) if i == 1
                             else ImageClip(insignia).with_duration(duracion))
            elementos.append(clip_insignia.with_position(INSIGNIA_POS))

        elementos += subtitulos

        audios = [voz]
        sfx = efecto_para_escena(i, duracion, impactos, whooshes)
        if sfx is not None:
            audios.append(sfx)
        for g in golpes:  # golpe de sonido flojito, sincronizado con el visual
            if impactos:
                try:
                    golpe = AudioFileClip(rng.choice(impactos))
                    audios.append(golpe.subclipped(0, min(0.4, golpe.duration)).with_volume_scaled(0.14).with_start(g))
                except Exception:
                    pass

        # bg_color opaco: sin máscaras intermedias, el render va varias veces más rápido
        clips.append(CompositeVideoClip(elementos, size=(ANCHO, ALTO), bg_color=(0, 0, 0))
                     .with_duration(duracion)
                     .with_audio(CompositeAudioClip(audios).with_duration(duracion)))
        t_global += duracion

    print("\n🎬 ENSAMBLANDO VÍDEO...")
    video = concatenate_videoclips(clips, method="chain")
    musica, credito = preparar_musica(video.duration)
    if musica is not None:
        video = video.with_audio(CompositeAudioClip([video.audio, musica]).with_duration(video.duration))
    try:  # que el golpe inicial + voz + música nunca saturen (margen extra: el AAC sube un poco los picos)
        pico = video.audio.max_volume(chunksize=2000)
        if pico > 0.85:
            video = video.with_audio(video.audio.with_volume_scaled(0.85 / pico))
    except Exception as e:
        print(f"   [!] No se pudo medir el volumen final: {e}")

    slug = re.sub(r"[^A-Za-z0-9]+", "_", normalizar_texto(personaje)).strip("_") or "short"
    ruta_final = f"video/{slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    print(f"\n🎬 RENDERIZANDO ({video.duration:.1f} s)...")
    t_render = time.time()
    video.write_videofile(ruta_final, fps=FPS, codec="libx264", audio_codec="aac", preset="veryfast",
                          threads=os.cpu_count() or 2, ffmpeg_params=["-crf", "20"])
    print(f"   ⏱️ Render: {time.time() - t_render:.0f} s")
    try:
        video.close()
    except Exception:
        pass
    print(f"   ⏱️ Vídeo montado en {time.time() - t0:.0f} s → {ruta_final}")
    return ruta_final, credito


# ============================================================
# MAIN
# ============================================================

def leer_argumentos():
    parser = argparse.ArgumentParser(description=f"Bot de Shorts {NOMBRE_CANAL}")
    parser.add_argument("--no-subir", action="store_true", help="genera el vídeo pero no lo publica ni toca el historial")
    parser.add_argument("--solo-guion", action="store_true", help="solo genera el guion (cache/ultimo_guion.json)")
    parser.add_argument("--guion", help="monta un guion JSON ya generado (no gasta tokens)")
    parser.add_argument("--stats", action="store_true", help="actualiza y muestra las estadísticas del canal")
    parser.add_argument("--tematica", choices=["comics", "videojuegos"], help="fuerza la temática de este vídeo")
    return parser.parse_args()


def cargar_guion_local(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        crudo = json.load(f)
    plan = crudo.pop("_plan", None) or {"personaje": clave_personaje(crudo.get("personaje")), "formato": "curiosidades"}
    plan.setdefault("rival", None)
    plan.setdefault("secuela_de", None)
    plan.setdefault("parte", None)
    if plan.get("personaje") not in PERSONAJES:
        plan["personaje"] = limpiar_texto(crudo.get("personaje")) or plan.get("personaje")
    return normalizar_guion(crudo, plan), plan


async def main():
    for flujo in (sys.stdout, sys.stderr):  # que los emojis/acentos no rompan la consola de Windows
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = leer_argumentos()
    ruta_guion = os.path.abspath(args.guion) if args.guion else None
    os.chdir(BASE_DIR)
    for carpeta in ("historial", "cache", "video", "musica_libre", "sfx_libre"):
        os.makedirs(carpeta, exist_ok=True)
    inicio = time.time()

    print("========================================")
    print(f"🚀 BOT {NOMBRE_CANAL.upper()}")
    print("========================================")

    videos = leer_historial()
    stats = cargar_stats()
    aplicar_stats(videos, stats)
    print(f"\n1. Historial: {len(videos)} vídeos ({sum(1 for v in videos if id_valido(v.get('video_id')))} con enlace de YouTube)")

    publicar = not (args.no_subir or args.solo_guion)
    youtube = None
    if publicar or args.stats:
        youtube = crear_servicio_youtube(permitir_navegador=True)
        if publicar and youtube is None:
            print("❌ Sin acceso a YouTube: se cancela antes de gastar tokens y minutos de render.")
            return 1
    if youtube is not None or (args.stats and YOUTUBE_API_KEY):
        cambio = actualizar_estadisticas(videos, stats, youtube)
        cambio = actualizar_retencion(videos, stats) or cambio
        if cambio:
            guardar_stats(stats)
            aplicar_stats(videos, stats)
    imprimir_resumen(videos, detallado=args.stats)
    if args.stats:
        return 0

    if ruta_guion:
        datos, plan = cargar_guion_local(ruta_guion)
        if not datos:
            print(f"❌ El guion {ruta_guion} no es válido.")
            return 1
    else:
        # Si un tema no sale sin inventar datos, se prueba con otro. Del segundo en adelante, con formato de
        # curiosidades: la introducción y la historia del artículo siempre lo cubren. Los formatos que piden algo
        # concreto (versión alternativa, debilidad...) fallan cuando el fragmento de Wikipedia no lo trae y la IA
        # tira de memoria (8-nov: Superman what_if y Darkseid debilidad tumbaron dos ejecuciones seguidas).
        for intento_tema in range(INTENTOS_TEMA):
            plan = planificar_video(videos, args.tematica)
            if intento_tema > 0 and plan.get("formato") != "nicho":
                plan.update(formato="vj_curiosidades" if plan.get("tematica") == "videojuegos" else "curiosidades",
                            rival=None, secuela_de=None, parte=None)
            contexto, plan["wiki"] = obtener_contexto(plan, videos)
            datos = await generar_guion(plan, videos, contexto)
            if datos:
                break
            if intento_tema < INTENTOS_TEMA - 1:
                print("\n🔁 Pruebo con otro tema, en formato de curiosidades (Wikipedia siempre lo cubre).")
                await asyncio.sleep(30)  # que se recupere el límite de tokens por minuto de Groq
        if not datos:
            print("❌ No se pudo generar un guion válido.")
            return 1

    datos = asignar_serie(datos, plan, videos)
    with open(RUTA_ULTIMO_GUION, "w", encoding="utf-8") as f:
        json.dump({**datos, "_plan": plan}, f, ensure_ascii=False, indent=2)

    print("\n✅ GUION LISTO")
    print(f"   Personaje: {datos['personaje']}  ·  Formato: {plan.get('formato')}")
    print(f"   Título:    {datos['titulo_youtube']}")
    print(f"   Rótulo:    {datos['titulo_pantalla']}")
    for n, e in enumerate(datos["escenas"], start=1):
        print(f"   {n}. {sin_asteriscos(e['texto'])}")
    if args.solo_guion:
        print(f"\nℹ️ Guion guardado en {RUTA_ULTIMO_GUION}. Móntalo con: python tiktokauto_friki.py --guion {RUTA_ULTIMO_GUION} --no-subir")
        return 0

    ruta_final, credito = await montar_video(datos)

    if not publicar:
        print(f"\nℹ️ Modo prueba: vídeo en {ruta_final} (no se publica ni se guarda en el historial).")
        return 0

    publicado, video_id = subir_a_youtube(youtube, ruta_final, datos, plan, credito)
    if not publicado:
        return 1
    guardar_en_historial(datos, plan, video_id)
    print(f"✅ Historial actualizado. Tiempo total: {time.time() - inicio:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
