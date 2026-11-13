# -*- coding: utf-8 -*-
"""
BRUCEPINGÜIN · Bot de YouTube Shorts automáticos sobre cómics (Marvel, DC y más) y videojuegos

Flujo: demanda y tendencias (visitas de Wikipedia) + visitas reales del canal -> tema, formato y variantes
       -> datos reales (Wikipedia) -> guion con Groq (cada escena lleva la cita literal que la demuestra)
       -> verificación + elección del mejor gancho (2.ª llamada) -> voz (Edge-TTS) -> imágenes (Bing vía DDGS,
       IA de respaldo) -> montaje (MoviePy) -> YouTube, programado a la hora de más público en Latinoamérica.
Montaje: karaoke, golpes en las palabras clave, onomatopeyas de cómic, tarjeta «VS» en los duelos, encuesta final
para que la gente comente y la mascota del canal (mascota/*.png, se dibuja con crear_mascota.py).

Uso:
  python tiktokauto_friki.py                 Genera un Short y lo programa en la siguiente hora buena
  python tiktokauto_friki.py --ya            Lo publica al momento (sin programar)
  python tiktokauto_friki.py --no-subir      Genera el vídeo sin publicarlo (no toca el historial)
  python tiktokauto_friki.py --solo-guion    Solo genera el guion (cache/ultimo_guion.json)
  python tiktokauto_friki.py --guion F.json  Monta un guion ya generado (0 tokens)
  python tiktokauto_friki.py --stats         Actualiza y muestra qué temas, formatos y variantes funcionan
  python tiktokauto_friki.py --tematica videojuegos   Fuerza la temática (comics o videojuegos) de este vídeo
  python tiktokauto_friki.py --tema "Batman" --formato versus   Fuerza el tema y/o el formato (para pruebas)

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
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from collections import defaultdict

import numpy as np
import requests
import edge_tts
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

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
# En Groq cada modelo tiene su propio límite (8.000 tokens/minuto). Si el principal está saturado, la verificación
# se hace con este: es más pequeño pero compara bien una frase con su cita (comprobado el 13-nov-2026).
# (qwen/qwen3.8-27b se descartó: inventa más y solo deja 1.000 tokens de salida por minuto.)
MODELO_RESERVA = "openai/gpt-oss-20b"
# gpt-oss "piensa" antes de responder y esos tokens se cobran como salida. "low" basta: con "medium" gasta 3.000
# tokens más por guion y, obligándole a copiar la cita de cada escena, no escribe mejor (pruebas del 13-nov-2026).
ESFUERZO_RAZONAMIENTO = os.getenv("ESFUERZO_RAZONAMIENTO", "low")
MAX_TOKENS_GUION = 2800
INTENTOS_GUION = 3   # intentos de guion por tema
INTENTOS_TEMA = 3    # temas que se prueban antes de rendirse (cabe de sobra en los 30 min del workflow)
# Verificación de hechos: 2.ª llamada que comprueba escena a escena que lo contado está en los datos de Wikipedia
# y, de paso, puntúa los ganchos candidatos. Hace falta: sin ella gpt-oss se inventa historias enteras aunque se
# le prohíba (7-nov-2026: "Iron Man se convirtió en una tostadora gigante", sin cifras ni nombres que lo delataran).
VERIFICAR_HECHOS = True
MAX_TOKENS_VERIFICACION = 1100

# Opcional: clave de la YouTube Data API para leer visitas aunque el token falle. Pégala aquí si la tienes.
YOUTUBE_API_KEY = ""
SCOPES_YOUTUBE = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # para leer visitas y aprender qué funciona
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # retención: qué % del vídeo ve la gente
]

# Nombre del canal para la descripción. Al publicar se lee el nombre real de YouTube; esto es solo por si falla.
NOMBRE_CANAL = "BrucePingüin"
# Súbela cada vez que cambie el montaje o el guion: se guarda en el historial y así --stats compara la retención
# de cada versión. v1 = vídeos antiguos; v2 = karaoke + golpes + más cortes + final en bucle;
# v3 = voz mexicana + mascota robot + onomatopeyas + corte con zoom + ganchos concretos + verificación de hechos;
# v4 = voz Giuseppe + mascota pingüino + series con número + horario de tarde-noche en Latinoamérica;
# v5 = temas por demanda y tendencias reales + guion con citas y varios ganchos + tarjeta VS + encuesta final
#      + imágenes filtradas y con el mismo tratamiento de color + publicación programada + variantes que se prueban solas.
VERSION_MONTAJE = "v5"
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
TOTAL_ESCENAS = 7                    # escenas que se piden por defecto (la variante "largo" lo cambia)
MIN_ESCENAS = 5                      # con menos escenas comprobadas no se publica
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

# ---- Variantes que el bot prueba solo (como un test A/B continuo) ----
# Cada vídeo sortea una opción de cada grupo, la apunta en el historial (VARIANTES) y, con las visitas y el enganche
# reales, las que rinden más salen más a menudo. Los números son el peso de partida.
ESCENAS_POR_LARGO = {"corto": 6, "medio": 7, "largo": 8}
VARIANTES = {
    # Los 115 primeros vídeos: a más palabras, más visitas (correlación 0,38). Los de 55-75 palabras son los peores.
    "largo": {"corto": 0.8, "medio": 2.0, "largo": 1.6},
    # Final del vídeo: encuesta con las dos opciones en pantalla, encuesta + aviso de suscribirse, o nada.
    "cta": {"encuesta": 1.5, "encuesta_sub": 1.5, "nada": 0.6},
    # Coletilla que enlaza el final con el principio cuando el Short se repite ("…¿Tú qué harías? Y es que" → gancho).
    "bucle": {"si": 1.5, "no": 1.0},
}

# ---- Demanda y tendencias (visitas reales de Wikipedia: gratis y sin clave) ----
# Popularidad = visitas/día del artículo en es.wikipedia + una parte de las de en.wikipedia.
# Tendencia = visitas de los últimos 4 días frente a la mediana de las 7 semanas anteriores: cuando sale un tráiler,
# un juego o una película, el tema se dispara y el bot se sube a la ola el mismo día (antes había que actualizar a
# mano la lista TENDENCIA cada mes). El 13-nov-2026: GTA VI x4,4 (sale el día 19), Doctor Doom x1,7 (Avengers).
DEMANDA = True
HORAS_DEMANDA = 20            # se refresca como mucho una vez al día (unas 50 peticiones a Wikipedia)
PESO_EN_DEMANDA = 0.15        # cuánto cuenta una visita de en.wikipedia frente a una de es.wikipedia
UMBRAL_TENDENCIA = 1.6        # a partir de x1,6 un tema "está de moda"
MIN_VISITAS_TENDENCIA = 250   # visitas/día mínimas para fiarse del pico (los artículos pequeños bailan mucho)
PROB_TENDENCIA = 0.4          # % de vídeos que se dedican a lo que está de moda, cuando hay algo
COOLDOWN_TENDENCIA = 3        # vídeos que deben pasar antes de repetir un tema de moda (el resto: COOLDOWN_PERSONAJE)
DESCUBRIR_JUEGOS = True       # añade solo al catálogo los videojuegos que entran en lo más visto de es.wikipedia
DIAS_JUEGO_DESCUBIERTO = 10   # días que sigue en el catálogo un juego descubierto desde la última vez que se vio

# ---- Publicación programada ----
# GitHub arranca los cron con 1-7 h de retraso (el de la 01:23 UTC salía a las 08:00 = 2 de la madrugada en México).
# El vídeo se sube en privado con hora de publicación y YouTube lo hace público a la hora exacta: mediodía, tarde y
# noche de México (UTC-6, sin cambio de hora), que es la tarde-noche de Argentina y Chile. Nunca dos a la vez.
PROGRAMAR_PUBLICACION = True
HORAS_PUBLICACION_UTC = ("18:30", "23:00", "02:30")   # 12:30, 17:00 y 20:30 en Ciudad de México
MARGEN_PUBLICACION_MIN = 20                            # minutos mínimos entre la subida y la publicación

RUTA_LOG = "historial/historial_friki.txt"     # historial legible: fuente de verdad (se sube a git)
RUTA_ARCHIVO = "historial/historial_antiguo.txt"  # opcional: vídeos antiguos (solo lectura, para aprender)
RUTA_STATS = "historial/estadisticas.json"     # visitas por vídeo (si se borra, se vuelve a descargar)
RUTA_ULTIMO_GUION = "cache/ultimo_guion.json"
RUTA_DEMANDA = "historial/demanda.json"        # visitas de Wikipedia por tema (se sube a git: se calcula 1 vez al día)
RUTA_DEMANDA_LOCAL = "cache/demanda.json"      # la misma, en las pruebas en local (no ensucia el repositorio)

rng = random.SystemRandom()


# ============================================================
# PERSONAJES Y FORMATOS
# ============================================================

PESO_TIER = {"S": 6.0, "A": 2.5, "B": 1.0}
BOOST_TENDENCIA = 1.6

# nombre en inglés (es el que mejor encuentra imágenes) -> (universo, tier, nombre en español si cambia)
# Tier S = lo que más se busca · A = muy conocidos · B = conocidos. El tier solo se usa mientras no haya visitas
# de Wikipedia de ese tema (ver DEMANDA); después manda la demanda real, y las visitas del canal lo ajustan.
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
    "Invisible Woman": ("Marvel", "B", "Mujer Invisible"),
    "Gwen Stacy": ("Marvel", "B", None),
    "Black Cat": ("Marvel", "B", "Gata Negra"),
    "Kitty Pryde": ("Marvel", "B", None),
    "Beast": ("Marvel", "B", "Bestia"),
    "Iceman": ("Marvel", "B", None),
    "Psylocke": ("Marvel", "B", None),
    "Wonder Man": ("Marvel", "B", "Hombre Maravilla"),
    "Luke Cage": ("Marvel", "B", None),
    "Jessica Jones": ("Marvel", "B", None),
    "Elektra": ("Marvel", "B", None),
    "Iron Fist": ("Marvel", "B", "Puño de Hierro"),
    "Spider-Man 2099": ("Marvel", "B", None),
    "Spider-Man Noir": ("Marvel", "B", None),
    "Red Hulk": ("Marvel", "B", "Hulk Rojo"),
    "Abomination": ("Marvel", "B", "Abominación"),
    "Old Man Logan": ("Marvel", "B", "Viejo Logan"),
    "Maestro": ("Marvel", "B", None),
    "Electro": ("Marvel", "B", None),
    "Vulture": ("Marvel", "B", "Buitre"),
    "Lizard": ("Marvel", "B", "Lagarto"),
    "Nick Fury": ("Marvel", "B", None),
    "War Machine": ("Marvel", "B", "Máquina de Guerra"),
    "Beta Ray Bill": ("Marvel", "B", None),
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
    "General Zod": ("DC", "B", None),
    "Deadshot": ("DC", "B", None),
    "King Shark": ("DC", "B", "Rey Tiburón"),
    "Wally West": ("DC", "B", None),
    "Superboy-Prime": ("DC", "B", None),
    "Hawkgirl": ("DC", "B", "Chica Halcón"),
    "Black Canary": ("DC", "B", "Canario Negro"),
    "Damian Wayne": ("DC", "B", None),
    "Tim Drake": ("DC", "B", None),
    "Batgirl": ("DC", "B", None),
    "John Stewart": ("DC", "B", None),
    "Guy Gardner": ("DC", "B", None),
    "Rorschach": ("DC", "B", None),
    # ---------------- OTROS UNIVERSOS (superhéroes de moda fuera de Marvel y DC) ----------------
    "Homelander": ("The Boys", "A", None),
    "Billy Butcher": ("The Boys", "B", None),
    "Soldier Boy": ("The Boys", "B", None),
    "Omni-Man": ("Invincible", "A", None),
    "Invincible": ("Invincible", "A", None),
    "Spawn": ("Image", "A", None),
    "Hellboy": ("Dark Horse", "B", None),
}

# Duelos que la gente discute de verdad (los "¿quién gana?" que más comentarios traen). Con estos se forman antes
# los vídeos de duelo; si ya se usaron todos los de un personaje, el rival se elige por universo y popularidad.
RIVALES_FAMOSOS = {
    "Batman": ["Iron Man", "Captain America", "Black Panther", "Moon Knight", "Wolverine", "Deathstroke", "Spider-Man"],
    "Superman": ["Thor", "Hulk", "Sentry", "Homelander", "Omni-Man", "Thanos", "Doomsday", "Black Adam"],
    "The Flash": ["Quicksilver", "Reverse-Flash", "Superman"],
    "Deadpool": ["Deathstroke", "Wolverine", "Lobo"],
    "Thanos": ["Darkseid", "Superman", "Galactus"],
    "Hulk": ["Doomsday", "Thor", "Juggernaut", "The Thing", "Superman", "Red Hulk"],
    "Wolverine": ["Sabretooth", "Deadpool", "Batman", "Hulk", "Lobo"],
    "Spider-Man": ["Batman", "Venom", "Green Goblin", "Miles Morales", "Captain America"],
    "Joker": ["Green Goblin", "Carnage", "Homelander"],
    "Wonder Woman": ["Thor", "Captain Marvel", "Superman"],
    "Green Lantern": ["Iron Man", "Silver Surfer", "Sinestro"],
    "Aquaman": ["Namor"], "Namor": ["Aquaman"],
    "Green Arrow": ["Hawkeye"], "Hawkeye": ["Green Arrow"],
    "Catwoman": ["Black Cat"], "Black Cat": ["Catwoman"],
    "Doctor Strange": ["Doctor Fate", "Scarlet Witch", "Doctor Doom"],
    "Darkseid": ["Thanos", "Galactus", "Superman"],
    "Homelander": ["Omni-Man", "Superman", "Soldier Boy", "Invincible"],
    "Omni-Man": ["Homelander", "Superman", "Invincible", "Thor"],
    "Invincible": ["Homelander", "Omni-Man", "Superman"],
    "Black Adam": ["Shazam", "Superman", "Thor"],
    "Venom": ["Carnage", "Spider-Man"], "Carnage": ["Venom", "Joker"],
    "Captain America": ["Batman", "Winter Soldier", "Iron Man"],
    "Iron Man": ["Batman", "Captain America", "Doctor Doom", "Green Lantern"],
    "Thor": ["Hulk", "Superman", "Wonder Woman", "Loki", "Shazam"],
    "Moon Knight": ["Batman", "Daredevil"],
    "Deathstroke": ["Deadpool", "Batman", "Winter Soldier"],
    "Lobo": ["Wolverine", "Deadpool", "Superman"],
    "Doomsday": ["Hulk", "Superman", "Juggernaut"],
    "Sentry": ["Superman", "Hulk", "Thor"],
    "Juggernaut": ["Hulk", "Doomsday"],
    "Scarlet Witch": ["Doctor Strange", "Raven", "Jean Grey"],
    "Magneto": ["Doctor Doom", "Professor X"],
    "Doctor Doom": ["Iron Man", "Doctor Strange", "Lex Luthor", "Darkseid"],
    "Spawn": ["Ghost Rider", "Batman", "Venom"],
    "Ghost Rider": ["Spawn", "Lobo"],
    "Daredevil": ["Batman", "Punisher", "Moon Knight"],
    "Punisher": ["Red Hood", "Daredevil", "Deathstroke"],
    "Red Hood": ["Punisher", "Winter Soldier"],
    "Quicksilver": ["The Flash"],
    "Shazam": ["Black Adam", "Thor", "Superman"],
}

# Empujón manual (opcional). Ya NO hace falta actualizarlo: las tendencias se detectan solas con las visitas de
# Wikipedia (ver DEMANDA). Úsalo solo si quieres forzar un personaje que el detector todavía no ve.
TENDENCIA = set()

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
    # ---- ampliación del 2026-11-13: artículos comprobados en Wikipedia ese día (existen y son de videojuegos) ----
    # sagas y juegos con mucho público en Latinoamérica
    "GTA Vice City": ("Grand Theft Auto", "A", None, "Grand Theft Auto: Vice City", True),
    "GTA IV": ("Grand Theft Auto", "B", "GTA 4", "Grand Theft Auto IV", True),
    "GTA III": ("Grand Theft Auto", "B", "GTA 3", "Grand Theft Auto III", True),
    "Carl Johnson": ("Grand Theft Auto", "B", None, "Carl Johnson (Grand Theft Auto)", True),
    "Trevor Philips": ("Grand Theft Auto", "B", None, "Trevor Philips", True),
    "Niko Bellic": ("Grand Theft Auto", "B", None, "Niko Bellic", True),
    "Bully": ("Bully", "B", None, "Bully (video game)", True),
    "Red Dead Redemption": ("Red Dead Redemption", "B", None, "Red Dead Redemption", True),
    "Free Fire": ("Free Fire", "A", None, "Free Fire (video game)", False),
    "Brawl Stars": ("Brawl Stars", "B", None, "Brawl Stars", False),
    "Clash of Clans": ("Clash of Clans", "B", None, "Clash of Clans", False),
    "Plants vs. Zombies": ("Plants vs. Zombies", "A", "Plantas contra Zombis", "Plants vs. Zombies (video game)", False),
    "Geometry Dash": ("Geometry Dash", "A", None, "Geometry Dash", False),
    "Subway Surfers": ("Subway Surfers", "B", None, "Subway Surfers", False),
    "Angry Birds": ("Angry Birds", "B", None, "Angry Birds (video game)", False),
    "Flappy Bird": ("Flappy Bird", "B", None, "Flappy Bird", False),
    "Pokémon Go": ("Pokémon", "B", None, "Pokémon Go", False),
    "The King of Fighters": ("The King of Fighters", "B", None, "The King of Fighters", False),
    "Metal Slug": ("Metal Slug", "B", None, "Metal Slug", False),
    "Tekken 3": ("Tekken", "B", None, "Tekken 3", False),
    "Tekken 8": ("Tekken", "B", None, "Tekken 8", False),
    "Street Fighter 6": ("Street Fighter", "B", None, "Street Fighter 6", False),
    "Mortal Kombat 11": ("Mortal Kombat", "B", None, "Mortal Kombat 11", True),
    "Scorpion": ("Mortal Kombat", "A", None, "Scorpion (Mortal Kombat)", True),
    "Sub-Zero": ("Mortal Kombat", "A", None, "Sub-Zero (Mortal Kombat)", True),
    "Ryu": ("Street Fighter", "B", None, "Ryu (Street Fighter)", False),
    "Dragon Ball Z: Budokai Tenkaichi": ("Dragon Ball", "A", None, "Dragon Ball Z: Budokai Tenkaichi", False),
    "Dragon Ball: Sparking! Zero": ("Dragon Ball", "B", None, "Dragon Ball: Sparking! Zero", False),
    "Age of Empires II": ("Age of Empires", "B", None, "Age of Empires II", False),
    "Need for Speed: Most Wanted": ("Need for Speed", "B", None, "Need for Speed: Most Wanted (2005 video game)", False),
    "Guitar Hero": ("Guitar Hero", "B", None, "Guitar Hero", False),
    "The Sims": ("The Sims", "B", "Los Sims", "The Sims", False),
    # Nintendo
    "The Legend of Zelda: Ocarina of Time": ("The Legend of Zelda", "A", "Zelda: Ocarina of Time", "The Legend of Zelda: Ocarina of Time", False),
    "The Legend of Zelda: Breath of the Wild": ("The Legend of Zelda", "A", "Zelda: Breath of the Wild", "The Legend of Zelda: Breath of the Wild", False),
    "The Legend of Zelda: Tears of the Kingdom": ("The Legend of Zelda", "B", "Zelda: Tears of the Kingdom", "The Legend of Zelda: Tears of the Kingdom", False),
    "Princess Zelda": ("The Legend of Zelda", "B", "Princesa Zelda", "Princess Zelda", False),
    "Super Mario Bros.": ("Super Mario", "A", None, "Super Mario Bros.", False),
    "Super Mario 64": ("Super Mario", "A", None, "Super Mario 64", False),
    "Super Mario World": ("Super Mario", "B", None, "Super Mario World", False),
    "Super Mario Galaxy": ("Super Mario", "B", None, "Super Mario Galaxy", False),
    "Super Mario Odyssey": ("Super Mario", "B", None, "Super Mario Odyssey", False),
    "Mario Kart 8": ("Mario Kart", "B", None, "Mario Kart 8", False),
    "Mario Kart World": ("Mario Kart", "B", None, "Mario Kart World", False),
    "Princess Peach": ("Super Mario", "B", "Princesa Peach", "Princess Peach", False),
    "Yoshi": ("Super Mario", "B", None, "Yoshi", False),
    "Wario": ("Super Mario", "B", None, "Wario", False),
    "Donkey Kong Country": ("Donkey Kong", "B", None, "Donkey Kong Country", False),
    "Donkey Kong Bananza": ("Donkey Kong", "B", None, "Donkey Kong Bananza", False),
    "Super Smash Bros. Ultimate": ("Super Smash Bros.", "A", None, "Super Smash Bros. Ultimate", False),
    "Animal Crossing: New Horizons": ("Animal Crossing", "B", None, "Animal Crossing: New Horizons", False),
    "Wii Sports": ("Wii", "B", None, "Wii Sports", False),
    "Pokémon Red and Blue": ("Pokémon", "A", "Pokémon Rojo y Azul", "Pokémon Red, Blue, and Yellow", False),
    "Pokémon Gold and Silver": ("Pokémon", "B", "Pokémon Oro y Plata", "Pokémon Gold and Silver", False),
    "Charizard": ("Pokémon", "A", None, "Charizard", False),
    "Eevee": ("Pokémon", "B", None, "Eevee", False),
    "Gengar": ("Pokémon", "B", None, "Gengar", False),
    "Mew": ("Pokémon", "B", None, "Mew (Pokémon)", False),
    # Sonic y clásicos
    "Shadow the Hedgehog": ("Sonic the Hedgehog", "A", None, "Shadow the Hedgehog", False),
    "Tails": ("Sonic the Hedgehog", "B", None, "Tails (Sonic the Hedgehog)", False),
    "Knuckles": ("Sonic the Hedgehog", "B", None, "Knuckles the Echidna", False),
    "Doctor Eggman": ("Sonic the Hedgehog", "B", None, "Doctor Eggman", False),
    "Spyro the Dragon": ("Spyro", "B", None, "Spyro the Dragon", False),
    "Final Fantasy VII": ("Final Fantasy", "B", None, "Final Fantasy VII", True),
    "Chrono Trigger": ("Chrono Trigger", "B", None, "Chrono Trigger", False),
    "Kingdom Hearts": ("Kingdom Hearts", "B", None, "Kingdom Hearts (video game)", False),
    "Max Payne": ("Max Payne", "B", None, "Max Payne (video game)", True),
    # consolas e historia del videojuego (dan muy buenas historias de desarrollo y polémicas)
    "PlayStation 2": ("PlayStation", "A", None, "PlayStation 2", False),
    "PlayStation 1": ("PlayStation", "B", None, "PlayStation (console)", False),
    "Nintendo 64": ("Nintendo", "B", None, "Nintendo 64", False),
    "Nintendo Switch": ("Nintendo", "B", None, "Nintendo Switch", False),
    "Nintendo NES": ("Nintendo", "B", None, "Nintendo Entertainment System", False),
    "Game Boy": ("Nintendo", "B", None, "Game Boy", False),
    "Nintendo Wii": ("Nintendo", "B", None, "Wii", False),
    "Xbox 360": ("Xbox", "B", None, "Xbox 360", False),
    "Sega Dreamcast": ("Sega", "B", None, "Dreamcast", False),
    "Atari 2600": ("Atari", "B", None, "Atari 2600", False),
    "E.T. Atari": ("Atari", "B", "E.T. de Atari", "E.T. the Extra-Terrestrial (video game)", False),
    "Polybius": ("Polybius", "B", None, "Polybius (urban legend)", True),
    # terror
    "Poppy Playtime": ("Poppy Playtime", "A", None, "Poppy Playtime", True),
    "Herobrine": ("Minecraft", "A", None, "Herobrine", True),
    "Steve": ("Minecraft", "B", None, "Steve (Minecraft)", False),
    "Creeper": ("Minecraft", "B", None, "Creeper (Minecraft)", False),
    "Silent Hill": ("Silent Hill", "B", None, "Silent Hill (video game)", True),
    "P.T.": ("Silent Hill", "B", None, "P.T. (video game)", True),
    "Resident Evil 4": ("Resident Evil", "A", None, "Resident Evil 4", True),
    "Resident Evil 2": ("Resident Evil", "B", None, "Resident Evil 2 (2019 video game)", True),
    "Resident Evil Village": ("Resident Evil", "B", None, "Resident Evil Village", True),
    "Albert Wesker": ("Resident Evil", "B", None, "Albert Wesker", True),
    "Jill Valentine": ("Resident Evil", "B", None, "Jill Valentine", True),
    "Lady Dimitrescu": ("Resident Evil", "B", None, "Lady Dimitrescu", True),
    "Dead Space": ("Dead Space", "B", None, "Dead Space (2008 video game)", True),
    "Outlast": ("Outlast", "B", None, "Outlast", True),
    "Little Nightmares": ("Little Nightmares", "B", None, "Little Nightmares", True),
    "Sans": ("Undertale", "B", None, "Sans (Undertale)", False),
    # aventuras y mundo abierto
    "God of War Ragnarök": ("God of War", "A", None, "God of War Ragnarök", True),
    "God of War 2018": ("God of War", "B", None, "God of War (2018 video game)", True),
    "The Witcher 3": ("The Witcher", "B", None, "The Witcher 3: Wild Hunt", True),
    "Skyrim": ("The Elder Scrolls", "A", None, "The Elder Scrolls V: Skyrim", True),
    "Fallout: New Vegas": ("Fallout", "B", None, "Fallout: New Vegas", True),
    "Mass Effect 2": ("Mass Effect", "B", None, "Mass Effect 2", True),
    "Baldur's Gate 3": ("Baldur's Gate", "B", None, "Baldur's Gate 3", True),
    "Clair Obscur: Expedition 33": ("Clair Obscur", "A", None, "Clair Obscur: Expedition 33", True),
    "Hollow Knight: Silksong": ("Hollow Knight", "A", None, "Hollow Knight: Silksong", True),
    "Hades": ("Hades", "B", None, "Hades (video game)", True),
    "Black Myth: Wukong": ("Black Myth", "B", None, "Black Myth: Wukong", True),
    "Bloodborne": ("Bloodborne", "B", None, "Bloodborne", True),
    "Sekiro": ("Sekiro", "B", None, "Sekiro: Shadows Die Twice", True),
    "Dark Souls III": ("Dark Souls", "B", None, "Dark Souls III", True),
    "Ghost of Tsushima": ("Ghost of Tsushima", "B", None, "Ghost of Tsushima", True),
    "Ghost of Yōtei": ("Ghost of Tsushima", "B", None, "Ghost of Yōtei", True),
    "Shadow of the Colossus": ("Shadow of the Colossus", "B", None, "Shadow of the Colossus", True),
    "Death Stranding": ("Death Stranding", "B", None, "Death Stranding", True),
    "Persona 5": ("Persona", "B", None, "Persona 5", True),
    "The Last of Us Part II": ("The Last of Us", "B", "The Last of Us Parte 2", "The Last of Us Part II", True),
    "Joel Miller": ("The Last of Us", "B", None, "Joel (The Last of Us)", True),
    "Uncharted 4": ("Uncharted", "B", None, "Uncharted 4: A Thief's End", True),
    "Nathan Drake": ("Uncharted", "B", None, "Nathan Drake", False),
    "Horizon Zero Dawn": ("Horizon", "B", None, "Horizon Zero Dawn", True),
    "Assassin's Creed II": ("Assassin's Creed", "B", None, "Assassin's Creed II", True),
    "Far Cry 3": ("Far Cry", "B", None, "Far Cry 3", True),
    "Dante": ("Devil May Cry", "B", None, "Dante (Devil May Cry)", True),
    "Agent 47": ("Hitman", "B", "Agente 47", "Agent 47", True),
    "Gordon Freeman": ("Half-Life", "B", None, "Gordon Freeman", True),
    "Portal 2": ("Portal", "B", None, "Portal 2", True),
    "Subnautica": ("Subnautica", "B", None, "Subnautica", True),
    "Stray": ("Stray", "B", None, "Stray (video game)", False),
    "Astro Bot": ("Astro Bot", "B", None, "Astro Bot", False),
    "Celeste": ("Celeste", "B", None, "Celeste (video game)", False),
    "It Takes Two": ("It Takes Two", "B", None, "It Takes Two (video game)", False),
    "Stardew Valley": ("Stardew Valley", "B", None, "Stardew Valley", False),
    "Terraria": ("Terraria", "B", None, "Terraria", False),
    "Balatro": ("Balatro", "B", None, "Balatro", False),
    "Garry's Mod": ("Garry's Mod", "B", None, "Garry's Mod", False),
    # superhéroes en videojuegos (une las dos temáticas del canal)
    "Marvel's Spider-Man": ("Marvel's Spider-Man", "A", None, "Marvel's Spider-Man (video game)", True),
    "Marvel's Spider-Man 2": ("Marvel's Spider-Man", "B", None, "Marvel's Spider-Man 2", True),
    "Batman: Arkham City": ("Batman: Arkham", "B", None, "Batman: Arkham City", True),
    "Batman: Arkham Knight": ("Batman: Arkham", "B", None, "Batman: Arkham Knight", True),
    "Injustice: Gods Among Us": ("Injustice", "B", None, "Injustice: Gods Among Us", True),
    "Marvel Rivals": ("Marvel Rivals", "B", None, "Marvel Rivals", False),
    "Marvel vs. Capcom 2": ("Marvel vs. Capcom", "B", None, "Marvel vs. Capcom 2: New Age of Heroes", False),
    # disparos y multijugador
    "Halo: Combat Evolved": ("Halo", "B", None, "Halo: Combat Evolved", True),
    "Halo 3": ("Halo", "B", None, "Halo 3", True),
    "Call of Duty: Black Ops": ("Call of Duty", "B", None, "Call of Duty: Black Ops", True),
    "Call of Duty: Modern Warfare 2": ("Call of Duty", "B", None, "Call of Duty: Modern Warfare 2", True),
    "Gears of War": ("Gears of War", "B", None, "Gears of War (video game)", True),
    "Doom Eternal": ("Doom", "B", None, "Doom Eternal", True),
    "Battlefield 6": ("Battlefield", "B", None, "Battlefield 6", False),
    "Left 4 Dead 2": ("Left 4 Dead", "B", None, "Left 4 Dead 2", False),
    "Team Fortress 2": ("Team Fortress", "B", None, "Team Fortress 2", False),
    "Counter-Strike 2": ("Counter-Strike", "B", None, "Counter-Strike 2", False),
    "Valorant": ("Valorant", "A", None, "Valorant", False),
    "Overwatch": ("Overwatch", "B", None, "Overwatch (2016 video game)", False),
    "Apex Legends": ("Apex Legends", "B", None, "Apex Legends", False),
    "PUBG": ("PUBG", "B", None, "PUBG: Battlegrounds", False),
    "Dota 2": ("Dota", "B", None, "Dota 2", False),
    "World of Warcraft": ("Warcraft", "B", None, "World of Warcraft", True),
    "Genshin Impact": ("Genshin Impact", "B", None, "Genshin Impact", False),
    "Rocket League": ("Rocket League", "B", None, "Rocket League", False),
    "Fall Guys": ("Fall Guys", "B", None, "Fall Guys", False),
    "Lethal Company": ("Lethal Company", "B", None, "Lethal Company", False),
    "Palworld": ("Palworld", "B", None, "Palworld", False),
    "Helldivers 2": ("Helldivers", "B", None, "Helldivers 2", False),
    "Monster Hunter Wilds": ("Monster Hunter", "B", None, "Monster Hunter Wilds", False),
}

# Empujón manual (opcional): las tendencias se detectan solas (ver DEMANDA). Solo para forzar algo a mano.
TENDENCIA_JUEGOS = set()

# "guia" = el enfoque del vídeo (qué buscar en los DATOS), no un guion paso a paso: antes se pedía "escena 3: quién
# lo creó; escena 4: qué cambió…" y, cuando Wikipedia no traía ese paso, la IA se lo inventaba para rellenar.
# vj_record (cifras y premios) se quitó el 13-nov-2026: era lo que más se deslizaba (27-28 % de enganche).
FORMATOS_JUEGOS = {
    "vj_curiosidades": {
        "peso": 3.0,
        "nombre": "Datos que no sabías",
        "guia": "Los datos REALES más sorprendentes de {p}: cosas de su creación, de su historia o de su mundo que "
                "ni un fan se espera. Del más curioso al más loco.",
    },
    "vj_secretos": {
        "peso": 3.0,
        "nombre": "Secretos que casi nadie encontró",
        "guia": "Secretos, trucos, glitches, mecánicas o detalles ocultos REALES de {p} que la mayoría de jugadores "
                "no conoce, y cómo se descubrieron o por qué existen.",
    },
    "vj_desarrollo": {
        "peso": 2.5,
        "nombre": "Cómo se creó (y lo que casi sale distinto)",
        "guia": "La historia REAL de cómo se creó {p}: cómo iba a ser al principio, qué se descartó, qué problema casi "
                "lo cancela y qué decisión lo cambió todo.",
    },
    "vj_lore": {
        "peso": 2.5,
        "solo_con_historia": True,
        "nombre": "Su historia más oscura",
        "guia": "La parte más oscura o trágica de la historia OFICIAL de {p}: qué pasó, por qué y qué consecuencias tuvo.",
    },
    "vj_polemica": {
        "peso": 1.5,
        "nombre": "La polémica que casi lo hunde",
        "guia": "Una polémica, demanda, censura o escándalo REAL de {p}: qué pasó, por qué fue tan grave y cómo acabó.",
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

EXTRA_ALIAS = {
    "flash": "The Flash", "kraven": "Kraven the Hunter", "kang": "Kang the Conqueror",
    "rocket": "Rocket Raccoon", "hombre arana": "Spider-Man", "the punisher": "Punisher",
    "castigador": "Punisher", "el castigador": "Punisher", "doctor muerte": "Doctor Doom",
    "dr doom": "Doctor Doom", "the joker": "Joker", "guason": "Joker", "the hulk": "Hulk",
    "mister freeze": "Mr. Freeze", "the riddler": "Riddler", "the penguin": "Penguin",
    "the sentry": "Sentry", "capitan america": "Captain America", "x 23": "X-23", "la cosa": "The Thing",
}

# Pesos revisados con los 157 vídeos del canal (nov. 2026): los duelos y "¿qué pasaría si...?" son lo que más gente
# retiene en el primer segundo (54-65 %) y los personajes de nicho también enganchan ("Este es X, capaz de…": 54-56 %);
# las "historias oscuras" contadas de forma vaga son lo que más se desliza (30-32 %). Las visitas reales siguen
# ajustándolos solas. "guia" = el enfoque (qué buscar en los DATOS), no un guion paso a paso.
FORMATOS = {
    "what_if": {
        "peso": 3.5,
        "nombre": "¿Qué pasaría si...? (universo alternativo)",
        "guia": "Universos alternativos REALES (What If, Elseworlds, Marvel Zombies, DCeased, Injustice, Old Man "
                "Logan, Kingdom Come...) donde {p} cambia, se corrompe, pierde el control o muere. Si una sola "
                "versión no da para todas las escenas, cuenta las 2 o 3 más bestias.",
    },
    "pelea_real": {
        "peso": 3.0,
        "nombre": "Su pelea real más brutal",
        "guia": "El combate más brutal que {p} tuvo DE VERDAD en un cómic oficial contra un rival conocido que "
                "aparezca en los DATOS: cómo empezó, el momento más salvaje, el giro y quién ganó. "
                "Pregunta final: quién gana la revancha, con los dos nombres.",
    },
    "versus": {
        "peso": 3.5,
        "nombre": "Duelo a muerte",
        "guia": "Análisis de un duelo hipotético: {p} contra {rival}. Escríbelo en condicional (ganaría, podría) y "
                "apoya cada argumento en un poder, una hazaña o una debilidad REAL de los DATOS; no narres una pelea "
                "inventada como si hubiera pasado. Gancho: «¿Quién gana: {p} o {rival}?» o la hazaña real que lo "
                "decide. Reparte las escenas entre los dos, guarda la carta decisiva para el final y da tu "
                "veredicto. Pregunta final: «¿{p} o {rival}?».",
    },
    "oscuro": {
        "peso": 2.0,
        "nombre": "Su historia más oscura",
        "guia": "Lo más oscuro y perturbador que {p} ha hecho o ha sufrido en un cómic oficial: qué pasó exactamente, "
                "quién lo causó y cómo terminó. Hechos concretos, no adjetivos.",
    },
    "version_rota": {
        "peso": 2.0,
        "nombre": "Su versión más rota",
        "guia": "Las versiones alternativas más poderosas o retorcidas de {p}, con su nombre real: qué las creó, "
                "qué hicieron y si alguien pudo pararlas.",
    },
    "curiosidades": {
        "peso": 2.0,
        "nombre": "Datos que casi nadie sabe",
        "guia": "Los datos reales más sorprendentes y menos conocidos de {p}: de su historia en los cómics, de sus "
                "poderes o de cómo se creó. Del más curioso al más loco.",
    },
    "tragedia": {
        "peso": 1.5,
        "nombre": "Su peor día",
        "guia": "La peor traición o tragedia real que sufrió {p} en los cómics: quién le hizo qué, el detalle más "
                "cruel y cómo le cambió.",
    },
    "debilidad": {
        "peso": 2.0,
        "nombre": "Su debilidad más absurda o peligrosa",
        "guia": "Las debilidades, límites o derrotas más sorprendentes de {p} que sean canon: de dónde vienen, cómo "
                "funcionan y quién las aprovechó.",
    },
    "poder_oculto": {
        "peso": 2.0,
        "nombre": "El poder que nadie recuerda",
        "guia": "Poderes, habilidades o hazañas reales de {p} que casi nadie recuerda y que lo hacen mucho más "
                "peligroso: cuándo los usó y qué consiguió con ellos.",
    },
    "absurdo": {
        "peso": 1.0,  # sin historia absurda en los DATOS, la IA se la inventa (Iron Man "tostadora"): poco peso
        "nombre": "Momento absurdo pero canon",
        "guia": "Lo más ridículo o surrealista que le ha pasado de verdad a {p} en un cómic oficial y que aparezca "
                "en los DATOS; si no traen nada así, cuenta los hechos más raros que sí aparezcan.",
    },
}

FORMATO_NICHO = {
    "nombre": "Personaje de culto con poderes alucinantes",
    # Estos ganchos retienen al 54-56 %: se mantiene la fórmula "Este es X, el … capaz de …"
    "guia": "Preséntalo desde cero a alguien que no lo conoce. Gancho: «Este es {p}, el [héroe o villano] de "
            "[su editorial] capaz de [su poder o hazaña más loca]». Después: de dónde salió, cómo funcionan sus "
            "poderes y lo más bestia que ha hecho según los DATOS. Pregunta final: «¿Merece su propia película: "
            "sí o no?».",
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

# Instrucciones fijas (van en el mensaje de sistema). Un solo prompt para cómics y videojuegos.
# Lo que más cambió el resultado en las pruebas del 13-nov-2026:
#  · "cita": la IA copia primero la frase exacta de Wikipedia y luego escribe la escena. Sin eso rellenaba con inventos
#    ("descubrió que su sangre era venenosa"); con eso, las 6 escenas salieron con su frase comprobable.
#  · el gancho es el clímax contado por adelantado, no el principio de la historia, y se escriben 3 para elegir.
#  · nada de ficha técnica (números de cómic, fechas, premios): eran los vídeos que más se deslizaban.
PROMPT_SISTEMA = """Eres el guionista de {canal}, un canal de YouTube Shorts en español sobre cómics y videojuegos. Tu público es latinoamericano, de 16 a 35 años, ve el vídeo en el móvil y desliza en un segundo si no le interesa. Tu trabajo: que no deslice y que llegue al final.

ESCRIBES un guion de {n} escenas (frases para leer en voz alta) y de {pmin} a {pmax} palabras en total, hecho SOLO con hechos de los DATOS.

MÉTODO (en este orden):
1. Lee los DATOS y quédate con lo más extremo: muertes, traiciones, transformaciones, poderes absurdos, secretos, decisiones que lo cambiaron todo. No con lo primero que aparece.
2. Si UNA historia tiene al menos {min_hechos} hechos distintos, cuéntala entera. Si los DATOS son varias historias o datos cortos, haz un TOP con los 2 o 3 más fuertes, de menos a más ("y hay una versión todavía peor"). Nunca estires una historia corta con relleno ni con detalles que no estén en los DATOS.
3. Para cada escena copia primero en "cita" la frase EXACTA de los DATOS (en inglés, de 4 a 15 palabras seguidas, tal cual aparecen) que la demuestra, y después escribe "texto" contando solo lo que dice esa cita. Cada escena usa una cita distinta. Solo la última escena (la pregunta) puede llevar la cita vacía.

GANCHO (escena 1, de 7 a 13 palabras):
- NO es el principio de la historia: es su momento más fuerte (el clímax, el resultado o lo más raro), contado por adelantado. Después la escena 2 puede retroceder ("Todo empezó cuando…").
- Nombra al personaje o juego por su nombre famoso y suelta ya ese hecho, concreto: algo que haga pensar "¿¡qué!?" incluso a quien lo conoce bien.
- Funciona: un hecho que parece imposible o contradictorio ("Luigi saltaba más alto que Mario"), un choque entre dos nombres famosos ("Hulk se comió a Wolverine"), un duelo ("¿Quién gana: Batman o Wolverine?") o "Este es X, el villano capaz de [hazaña loca]".
- No funciona: lo que todo el mundo sabe ("Batman vio morir a sus padres"), premios, ventas o rankings ("ganó 39 premios"), promesas vagas ("el secreto que oculta", "lo que nadie sabe", "datos que no conocías"), fechas o números de cómic, ni empezar por "¿Sabías que", "Descubre", "Conoce", "Hoy" o "Imagina".
- En "ganchos_alternativos" escribe otras 2 formulaciones del MISMO hecho, con las mismas reglas.
{ejemplos}
DESARROLLO (escenas 2 a {pen}; cada una de 11 a 17 palabras, nunca menos de 10):
- Escena 2: sube la apuesta o abre una intriga ("Pero lo peor vino después"). Nada de contexto aburrido aquí.
- Cada escena cuenta un hecho NUEVO y concreto: qué pasó, quién lo hizo, cómo, qué consecuencia tuvo. Encadénalas con "pero", "así que", "hasta que", "el problema:", "y entonces", "y hay algo peor".
- Cuenta lo que PASA (trama, poderes, decisiones, secretos del juego o de su creación). Evita la ficha técnica: nada de números de cómic, fechas de publicación, guionistas, dibujantes, premios, notas ni ventas, salvo que eso sea justo lo sorprendente.
- El hecho más fuerte después del gancho va en la escena {pen}: es el premio por quedarse.

FINAL (escena {n}, de 8 a 14 palabras): un remate corto y una pregunta que se responda con UNA palabra eligiendo entre dos opciones concretas ("¿Batman o Wolverine?", "¿Héroe o villano?", "¿Lo perdonarías: sí o no?"). Escribe esas dos opciones, de 1 a 3 palabras cada una, en "opciones".

ESTILO: español latino neutro, como se lo contarías a un amigo: frases cortas, verbos de acción, cero relleno. Nada de "vosotros" ni palabras de España ("vale", "tío", "mola", "flipar", "guay") y nunca "coger". Prohibido: "icónico", "épico", "fascinante", "cabe mencionar", "sin lugar a dudas", "en resumen", emojis, numeraciones y paréntesis. Cifras siempre con dígitos. Los nombres de juegos y personajes, en su forma oficial. En cada escena marca 1 o 2 palabras clave así: *PALABRA* (una sola palabra entre asteriscos).

VERDAD (lo más importante): no inventes escenas, poderes, cifras, nombres ni resultados, no mezcles historias distintas como si fueran una, no exageres lo que dicen los DATOS ("se inspiró en" no es "robó") y copia los nombres propios tal cual. Un guion menos espectacular pero verdadero vale más que uno inventado: cada escena se comprueba contra su cita.

IMÁGENES: por escena, 3 búsquedas distintas para Bing Images en inglés (3 a 6 palabras) que muestren lo que se narra, con el nombre oficial en inglés de quien aparece. Ej.: "Venom eating Spider-Man comic", "Kratos Blades of Chaos God of War".

METADATOS:
- fuente: el cómic, saga, película o juego REAL en que se basa (con el año solo si sale en los DATOS). Decídelo antes de escribir.
- titulo_youtube: máximo 60 caracteres, concreto e intrigante, con el nombre del personaje o juego. Ej.: "El día que Wolverine mató a todos los X-Men", "Por qué Mario se llamaba Jumpman".
- titulo_pantalla: de 3 a 6 palabras en MAYÚSCULAS que resuman el gancho. Ej.: "WOLVERINE MATÓ A LOS X-MEN".
- descripcion_youtube: 1 o 2 frases con las palabras que la gente busca.
- resumen: máximo 20 palabras con los hechos concretos que cuentas."""

# Ganchos reales del canal con su enganche (% que no deslizó). Se usan mientras el historial tenga pocos datos;
# después ejemplos_ganchos() pone los mejores y los peores del propio historial, así el guion aprende solo.
GANCHOS_REFERENCIA = [
    (65, "¿Qué pasaría si Drax luchara contra Lobo, el cazarrecompensas más temible?"),
    (58, "Luigi fue el primer personaje que saltó más alto que Mario."),
    (56, "Este es Maggott, el mutante de Marvel capaz de devorar materia con sus babosas."),
    (55, "Pikachu nació de la mano de Atsuko Nishida, no de Ken Sugimori."),
    (32, "Batman vio a sus padres morir… y juró luchar contra el crimen."),
    (28, "Batman: Arkham Asylum arrasó en 2009 con premios que nadie esperaba."),
    (27, "Half-Life 2 se llevó 39 premios Juego del Año."),
    (17, "Link dejó su icónico verde en Breath of the Wild."),
]

# Orden pensado: primero la fuente real (ancla los hechos), luego cada escena con su cita ANTES del texto,
# y al final los ganchos alternativos y el título, cuando ya sabe qué historia cuenta.
ESQUEMA_GUION = {
    "type": "object",
    "properties": {
        "fuente": {"type": "string"},
        # Sin minItems/maxItems: Groq no los impone al generar, solo valida después y devuelve error 400
        # (= otra llamada pagada). El número de escenas e imágenes se ajusta en local en normalizar_guion().
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cita": {"type": "string"},
                    "texto": {"type": "string"},
                    "imagenes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["cita", "texto", "imagenes"],
                "additionalProperties": False,
            },
        },
        "ganchos_alternativos": {"type": "array", "items": {"type": "string"}},
        "opciones": {"type": "array", "items": {"type": "string"}},
        "titulo_youtube": {"type": "string"},
        "titulo_pantalla": {"type": "string"},
        "descripcion_youtube": {"type": "string"},
        "resumen": {"type": "string"},
    },
    "required": ["fuente", "escenas", "ganchos_alternativos", "opciones", "titulo_youtube", "titulo_pantalla",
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
        "maestro", "spawn", "invincible", "iceman", "black cat", "abomination", "elektra", "electro",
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
            resp = _consulta_analytics(servicio, dimensions="video", filters="video==" + ",".join(lote),
                                       metrics="views,engagedViews,averageViewDuration,averageViewPercentage,"
                                               "subscribersGained,shares",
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
    for vid, vistas, enganchadas, seg, pct, subs, compartidos in filas:
        if not pct:
            continue
        info = stats.setdefault(vid, {})
        info.update({"pct_visto": round(float(pct), 1), "seg_vistos": round(float(seg), 1), "ret_ts": ahora,
                     "subs": int(subs or 0), "compartidos": int(compartidos or 0)})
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


def puntuacion_video(v, media_enganche, suelo=0):
    """Log-visitas + el enganche respecto a la media del canal (convertido a log-visitas con PESO_ENGANCHE).
    El enganche depende del gancho y del tema, no de la suerte del día, así que separa antes lo bueno de lo malo.
    'suelo': un vídeo que YouTube no llegó a repartir (16 visitas el 11-nov) no es culpa del tema; sin suelo
    hundía él solo a su personaje y a su formato."""
    p = math.log1p(max(v["views"], suelo))
    if media_enganche is not None and isinstance(v.get("enganche"), (int, float)):
        p += PESO_ENGANCHE * (v["enganche"] - media_enganche)
    return p


def multiplicadores(videos, campo):
    """Cuánto rinde cada personaje/formato/variante respecto a la media del canal (media suavizada de
    puntuacion_video). x1.0 = normal, x2.0 = suele sacar ~el doble. Con pocos datos se queda cerca de 1."""
    datos = videos_con_stats(videos)
    if len(datos) < MIN_VIDEOS_STATS:
        return {}
    enganches = [v["enganche"] for v in datos if isinstance(v.get("enganche"), (int, float))]
    media_eng = statistics.mean(enganches) if len(enganches) >= 5 else None
    suelo = 0.25 * statistics.median(v["views"] for v in datos)
    puntos = [(v, puntuacion_video(v, media_eng, suelo)) for v in datos]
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
    for grupo in VARIANTES:  # el test A/B continuo: qué opción de cada variante rinde más
        por_opcion = defaultdict(list)
        for v in datos:
            if v.get(f"var_{grupo}"):
                por_opcion[v[f"var_{grupo}"]].append(v)
        if len(por_opcion) > 1:
            print(f"   Variante «{grupo}»: " + " · ".join(
                f"{o} {fmt(statistics.median(x['views'] for x in l))} visitas, {enganche_txt(l)} ({len(l)})"
                for o, l in sorted(por_opcion.items(), key=lambda kv: -statistics.median(x["views"] for x in kv[1]))))
    de_moda = [v for v in datos if v.get("tendencia")]
    if de_moda and len(de_moda) < len(datos):
        resto = [v for v in datos if not v.get("tendencia")]
        print(f"   Temas de moda: {fmt(statistics.median(v['views'] for v in de_moda))} visitas de mediana "
              f"({len(de_moda)} vídeos) frente a {fmt(statistics.median(v['views'] for v in resto))} del resto.")
    con_subs = [v for v in datos if isinstance(v.get("subs"), (int, float))]
    if con_subs:
        print("   Vídeos que más suscriptores trajeron: " + " · ".join(
            f"{recortar(v.get('titulo') or v.get('personaje'), 34)} (+{v['subs']})"
            for v in sorted(con_subs, key=lambda x: -x["subs"])[:4]))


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
    usados = {clave_personaje(v.get("rival")) for v in videos
              if v.get("rival") and clave_personaje(v.get("personaje")) == personaje}
    famosos = [r for r in RIVALES_FAMOSOS.get(personaje, []) if r in PERSONAJES and r not in usados]
    if famosos and rng.random() < 0.75:  # los duelos que la gente discute de verdad, primero
        return rng.choice(famosos)
    universo = PERSONAJES.get(personaje, ("Marvel",))[0]
    mismo_universo = rng.random() < 0.8  # del mismo universo suelen haberse enfrentado de verdad: menos inventos
    for mismo in (mismo_universo, not mismo_universo):  # si en su universo no hay nadie (The Boys), del otro lado
        pesos = {n: PESO_TIER[t] for n, (u, t, _) in PERSONAJES.items()
                 if n != personaje and t in ("S", "A") and (u == universo) == mismo and n not in usados}
        rival = eleccion_ponderada(pesos)
        if rival:
            return rival
    return rng.choice([n for n in PERSONAJES if n != personaje])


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


def factor_tendencia(ratio):
    """Empujón (o freno) por tendencia: x1,7 de visitas -> x2,2 de peso; x3 o más -> x5,2; a la baja, hasta x0,65."""
    return min(3.0, max(0.75, ratio or 1.0)) ** 1.5


def peso_tema(tema, tier, demanda, empujon_manual=()):
    """Peso de un tema al sortear: su demanda real (visitas de Wikipedia) por su tendencia. Sin datos, su tier."""
    d = ((demanda or {}).get("temas") or {}).get(tema)
    if d and isinstance(d.get("base"), (int, float)):
        mediana = (demanda.get("mediana") or 300.0) + 80.0
        peso = max(0.35, min(9.0, 2.0 * ((d["base"] + 80.0) / mediana) ** 0.5)) * factor_tendencia(d.get("ratio"))
    else:
        peso = PESO_TIER[tier]
    return peso * (BOOST_TENDENCIA if tema in empujon_manual else 1.0)


def temas_de_moda(demanda):
    """Temas del catálogo cuyas visitas se han disparado estos días: {tema: ratio}."""
    return {t: d["ratio"] for t, d in ((demanda or {}).get("temas") or {}).items()
            if (t in PERSONAJES or t in JUEGOS) and (d.get("ratio") or 0) >= UMBRAL_TENDENCIA
            and (d.get("reciente") or 0) >= MIN_VISITAS_TENDENCIA}


def tema_de_moda(videos, demanda, tematica=None):
    """Sortea un tema de moda (más peso cuanto mayor es el pico y más gente lo busca). No repite el de los últimos
    COOLDOWN_TENDENCIA vídeos ni uno que ya lleve 4 de los últimos 12: subirse a la ola, no quemarla."""
    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_TENDENCIA:]}
    ultimos = [clave_personaje(v.get("personaje")) for v in videos[-12:]]
    temas = (demanda or {}).get("temas") or {}
    pesos = {t: (ratio - 1.0) * math.sqrt(temas[t]["reciente"]) for t, ratio in temas_de_moda(demanda).items()
             if t not in recientes and ultimos.count(t) < 4
             and (tematica is None or tematica_de(t) == tematica)}
    return eleccion_ponderada(pesos)


def elegir_variantes(videos, explorar=False):
    """Sortea una opción de cada grupo de VARIANTES; con datos, las que rinden más pesan más."""
    elegidas = {}
    for grupo, opciones in VARIANTES.items():
        mult = {} if explorar else multiplicadores(videos, f"var_{grupo}")
        elegidas[grupo] = (eleccion_ponderada({o: w * mult.get(o, 1.0) for o, w in opciones.items()})
                           or next(iter(opciones)))
    return elegidas


def formato_juego(plan, videos, mult_f, forzar=None):
    plan["tematica"] = "videojuegos"
    con_historia = JUEGOS[plan["personaje"]][4]
    if forzar in FORMATOS_JUEGOS:
        plan["formato"] = forzar
        return plan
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


def formato_comic(plan, videos, mult_f, forzar=None):
    plan["tematica"] = "comics"
    if forzar in FORMATOS or forzar == "nicho":
        plan["formato"] = forzar
    else:
        ultimos = [v.get("formato") for v in videos[-2:]]
        hechos = {(clave_personaje(v.get("personaje")), v.get("formato")) for v in videos}
        usados = {clave_personaje(v.get("rival")) for v in videos
                  if v.get("rival") and clave_personaje(v.get("personaje")) == plan["personaje"]}
        pesos_f = {}
        for clave, f in FORMATOS.items():
            w = f["peso"] * mult_f.get(clave, 1.0)
            if clave in ultimos:
                w *= 0.35
            if (plan["personaje"], clave) in hechos and clave != "versus":
                w *= 0.3
            if clave == "versus" and any(r not in usados for r in RIVALES_FAMOSOS.get(plan["personaje"], [])):
                w *= 1.4  # le queda un duelo de los que la gente discute de verdad
            pesos_f[clave] = w
        plan["formato"] = eleccion_ponderada(pesos_f) or "curiosidades"
    if plan["formato"] == "versus":
        plan["rival"] = elegir_rival(plan["personaje"], videos)
    return plan


def planificar_juego(videos, plan, mult_p, mult_f, demanda=None):
    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {tema: peso_tema(tema, tier, demanda, TENDENCIA_JUEGOS) * mult_p.get(tema, 1.0)
             for tema, (_, tier, _, _, _) in JUEGOS.items() if tema not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(JUEGOS))
    return formato_juego(plan, videos, mult_f)


def planificar_video(videos, forzar_tematica=None, demanda=None, forzar_tema=None, forzar_formato=None):
    explorar = rng.random() < PROB_EXPLORACION
    mult_p = {} if explorar else multiplicadores(videos, "personaje")
    mult_f = {} if explorar else multiplicadores(videos, "formato")
    variantes = elegir_variantes(videos, explorar)
    plan = {"personaje": None, "formato": None, "rival": None, "secuela_de": None, "parte": None,
            "exploracion": explorar, "tematica": "comics", "tendencia": None, "variantes": variantes,
            "n_escenas": ESCENAS_POR_LARGO.get(variantes.get("largo"), TOTAL_ESCENAS)}

    if forzar_tema:  # --tema: para pruebas
        plan["personaje"] = clave_personaje(forzar_tema)
        if plan["personaje"] in JUEGOS:
            return formato_juego(plan, videos, mult_f, forzar_formato)
        if plan["personaje"] not in PERSONAJES and forzar_formato not in FORMATOS:
            forzar_formato = "nicho"
        return formato_comic(plan, videos, mult_f, forzar_formato)
    if forzar_tematica == "videojuegos" and forzar_formato is None and (explorar or rng.random() >= PROB_TENDENCIA):
        return planificar_juego(videos, plan, mult_p, mult_f, demanda)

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

    # Lo que está de moda ahora mismo (tráiler, estreno, lanzamiento): la gente ya lo está buscando
    if DEMANDA and not explorar and rng.random() < PROB_TENDENCIA:
        tema = tema_de_moda(videos, demanda, forzar_tematica)
        if tema:
            plan.update(personaje=tema, tendencia=round(temas_de_moda(demanda)[tema], 2))
            return (formato_juego if tema in JUEGOS else formato_comic)(plan, videos, mult_f, forzar_formato)

    if forzar_tematica == "videojuegos" or (forzar_tematica is None
                                            and rng.random() < prob_videojuegos(videos, explorar)):
        return planificar_juego(videos, plan, mult_p, mult_f, demanda)

    if forzar_formato is None and rng.random() < max(0.04, min(0.25, PROB_NICHO * mult_f.get("nicho", 1.0))):
        usados = {normalizar_texto(v.get("personaje")) for v in videos}
        libres = [n for n in NICHO if normalizar_texto(n) not in usados]
        if libres:  # agotados los de culto, sigue con los personajes de siempre
            plan.update(formato="nicho", personaje=rng.choice(libres))
            return plan

    recientes = {clave_personaje(v.get("personaje")) for v in videos[-COOLDOWN_PERSONAJE:]}
    pesos = {nombre: peso_tema(nombre, tier, demanda, TENDENCIA) * mult_p.get(nombre, 1.0)
             for nombre, (_, tier, _) in PERSONAJES.items() if nombre not in recientes}
    plan["personaje"] = eleccion_ponderada(pesos) or rng.choice(list(PERSONAJES))
    return formato_comic(plan, videos, mult_f, forzar_formato)


# ============================================================
# DEMANDA Y TENDENCIAS (visitas de Wikipedia: qué busca la gente hoy)
# ============================================================
# Todo con la API pública de Wikipedia (gratis, sin clave). Se calcula una vez al día y se guarda en
# historial/demanda.json, que el workflow sube a git con el resto del historial.

NS_WIKI = ("Wikipedia:", "Especial:", "Archivo:", "Anexo:", "Categoría:", "Portal:", "Ayuda:", "Plantilla:",
           "Usuario:", "Wikiproyecto:", "Special:", "File:")


def _cargar_json(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _guardar_json(ruta, datos):
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, ruta)


def _wiki_paginas(titulos, props, api=None, hasta=None, **extra):
    """Varias páginas por petición (lotes de 50 títulos, siguiendo los 'continue' de la API).
    Devuelve {título pedido: página}; el título final tras las redirecciones queda en página["title"].
    'hasta' = time.time() límite: si se pasa, lanza TimeoutError (que no se coma los minutos del workflow)."""
    resultado = {}
    titulos = list(dict.fromkeys(t for t in titulos if t))
    for i in range(0, len(titulos), 50):
        lote = titulos[i:i + 50]
        params = {"action": "query", "titles": "|".join(lote), "redirects": 1, "prop": props, **extra}
        paginas, saltos = {}, {}
        for _ in range(20):
            if hasta and time.time() > hasta:
                raise TimeoutError("Wikipedia tarda demasiado")
            consulta = _wiki(params, api=api or WIKI_API)
            q = consulta.get("query", {})
            for x in q.get("normalized", []) + q.get("redirects", []):
                saltos[x["from"]] = x["to"]
            for p in q.get("pages", []):
                actual = paginas.setdefault(p["title"], {})
                for k, v in p.items():
                    if k == "pageviews" and isinstance(v, dict):
                        actual.setdefault("pageviews", {}).update(v)
                    elif k == "langlinks" and isinstance(v, list):
                        actual["langlinks"] = actual.get("langlinks", []) + v
                    else:
                        actual[k] = v
            if "continue" not in consulta:
                break
            params = {**params, **consulta["continue"]}
            time.sleep(0.35)
        for t in lote:
            final = t
            for _ in range(4):
                final = saltos.get(final, final)
            if final in paginas:
                resultado[t] = paginas[final]
        time.sleep(0.4)
    return resultado


def _visitas(pagina, minimo=20):
    """(mediana diaria de las semanas anteriores, media de los últimos 4 días) de una página, o None."""
    pv = (pagina or {}).get("pageviews") or {}
    valores = [pv[d] for d in sorted(pv)]
    while valores and valores[-1] is None:  # los días aún sin calcular llegan vacíos
        valores.pop()
    valores = [x or 0 for x in valores]
    if len(valores) < minimo:
        return None
    return float(statistics.median(valores[:-7])), float(statistics.mean(valores[-4:]))


def _candidatos_wiki(personaje):
    universo = universo_de(personaje)
    return [c for c in (WIKI_TITULOS.get(personaje), f"{personaje} (character)",
                        f"{personaje} ({universo} Comics)" if universo else None, f"{personaje} (comics)", personaje) if c]


def _aplicar_descubiertos(demanda):
    """Mete en el catálogo (solo en memoria) los videojuegos descubiertos en lo más visto de Wikipedia."""
    cambio = False
    for nombre, d in ((demanda or {}).get("descubiertos") or {}).items():
        if nombre not in JUEGOS and nombre not in PERSONAJES and d.get("en"):
            # sin historia "oscura" comprobada: solo formatos de datos, secretos, desarrollo y polémicas
            JUEGOS[nombre] = (nombre, "A", None, d["en"], False)
            cambio = True
    if cambio:
        _mapa_alias.cache_clear()


def _descubrir_juegos(demanda, hasta):
    """Videojuegos entre los artículos más vistos de es.wikipedia (ayer y anteayer) que no están en el catálogo:
    lanzamientos y juegos de los que todo el mundo habla. Se quedan DIAS_JUEGO_DESCUBIERTO días."""
    vistas, dias = defaultdict(int), 0
    for atras in range(1, 6):
        dia = datetime.now(timezone.utc) - timedelta(days=atras)
        r = requests.get("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/es.wikipedia/all-access/"
                         f"{dia:%Y/%m/%d}", headers=WIKI_HEADERS, timeout=15)
        if r.status_code != 200:
            continue
        dias += 1
        for a in r.json()["items"][0]["articles"]:
            if not a["article"].startswith(NS_WIKI):
                vistas[a["article"].replace("_", " ")] += a["views"]
        if dias == 2:
            break
    if not dias:
        return
    top = sorted(vistas, key=lambda t: -vistas[t])[:300]
    paginas = _wiki_paginas(top, "description|langlinks", api=WIKI_API_ES, hasta=hasta, lllang="en", lllimit="max")
    en_catalogo = {normalizar_texto(info[3]) for info in JUEGOS.values()} | {normalizar_texto(k) for k in JUEGOS}
    descubiertos = demanda.setdefault("descubiertos", {})
    ahora = time.time()
    for titulo_es, p in paginas.items():
        descripcion = (p.get("description") or "").lower()
        enlaces = p.get("langlinks") or []
        if not descripcion.startswith("videojuego") or not enlaces:
            continue  # "videojuego de 2026": fuera consolas, empresas, películas y series
        en = enlaces[0]["title"]
        nombre = re.sub(r"\s*\([^)]*\)\s*$", "", en).strip()
        if normalizar_texto(en) in en_catalogo or normalizar_texto(nombre) in en_catalogo or nombre in PERSONAJES:
            continue
        descubiertos[nombre] = {"en": en, "es": p.get("title") or titulo_es, "visto": ahora,
                                "vistas": round(vistas.get(titulo_es, 0) / dias)}
    for nombre in [n for n, d in descubiertos.items() if ahora - d.get("visto", 0) > DIAS_JUEGO_DESCUBIERTO * 86400]:
        del descubiertos[nombre]
    for nombre in sorted(descubiertos, key=lambda n: -descubiertos[n].get("vistas", 0))[12:]:
        del descubiertos[nombre]  # como mucho 12 a la vez
    if descubiertos:
        print("   🆕 Juegos descubiertos en lo más visto: " + ", ".join(sorted(descubiertos)))
    _aplicar_descubiertos(demanda)


def actualizar_demanda(en_repo=False, forzar=False):
    """Visitas de Wikipedia de cada tema del catálogo -> demanda y tendencia. Una vez al día (HORAS_DEMANDA).
    · A diario: visitas de en.wikipedia de todo el catálogo (8 peticiones) -> tendencia de cada tema.
    · Por tandas (1/5 del catálogo cada día): visitas de es.wikipedia, que es el público del canal pero cuesta 8
      peticiones por cada 50 artículos. La popularidad cambia despacio; la tendencia sale del inglés, que es diaria.
    en_repo: se guarda en historial/ (lo sube el workflow); en las pruebas, en cache/ para no tocar el repositorio.
    Si Wikipedia falla, se sigue con lo último guardado (o con los tiers S/A/B si no hay nada)."""
    if not DEMANDA:
        return {}
    demanda = max((_cargar_json(r) for r in (RUTA_DEMANDA, RUTA_DEMANDA_LOCAL)), key=lambda d: d.get("ts", 0))
    _aplicar_descubiertos(demanda)
    if not forzar and time.time() - demanda.get("ts", 0) < HORAS_DEMANDA * 3600:
        return demanda
    print("\n📈 Midiendo demanda y tendencias (visitas de Wikipedia)...")
    t0 = time.time()
    hasta = t0 + 170
    try:
        if DESCUBRIR_JUEGOS:
            try:
                _descubrir_juegos(demanda, hasta)
            except Exception as e:
                print(f"   [!] No se pudieron buscar juegos nuevos: {str(e)[:100]}")
        # 1) artículo en inglés de cada personaje de cómic (se resuelve una vez y se guarda; 40 por pasada)
        articulos = demanda.setdefault("articulos", {})
        pendientes = [p for p in PERSONAJES if not articulos.get(p)][:40]
        if pendientes:
            paginas = _wiki_paginas([c for p in pendientes for c in _candidatos_wiki(p)], "description|pageprops",
                                    hasta=hasta)
            for p in pendientes:
                for c in _candidatos_wiki(p):
                    pagina = paginas.get(c)
                    a_mano = c == WIKI_TITULOS.get(p) and pagina and not pagina.get("missing")
                    if a_mano or _es_pagina_de_comic(pagina):
                        articulos[p] = pagina["title"]
                        break
        en_de = {tema: info[3] for tema, info in JUEGOS.items()}
        en_de.update({p: articulos[p] for p in PERSONAJES if articulos.get(p)})
        # 2) visitas en en.wikipedia (tendencia) + título del artículo en español
        en = _wiki_paginas(list(en_de.values()), "pageviews|langlinks", hasta=hasta,
                           pvipdays=60, lllang="es", lllimit="max")
        titulos_es = demanda.setdefault("titulos_es", {})
        for tema, titulo_en in en_de.items():
            enlace = (en.get(titulo_en, {}).get("langlinks") or [{}])[0].get("title")
            if enlace:
                titulos_es[tema] = enlace
        # 3) visitas en es.wikipedia, por tandas: los temas que aún no la tienen y la quinta parte que toca hoy
        visitas_es = demanda.setdefault("visitas_es", {})
        hoy = int(time.time() // 86400)
        toca = [t for i, t in enumerate(sorted(titulos_es)) if t in en_de and (t not in visitas_es or i % 5 == hoy % 5)]
        toca = sorted(toca, key=lambda t: t in visitas_es)[:90]  # primero los que faltan; como mucho 90 por pasada
        try:
            es = _wiki_paginas([titulos_es[t] for t in toca], "pageviews", api=WIKI_API_ES, hasta=hasta, pvipdays=30)
            for t in toca:
                v = _visitas(es.get(titulos_es[t]), minimo=10)
                if v:
                    visitas_es[t] = round(v[0], 1)
        except Exception as e:
            print(f"   [!] Sin visitas nuevas de es.wikipedia ({str(e)[:80]}): se usan las guardadas.")
        temas = {}
        for tema, titulo_en in en_de.items():
            v_en = _visitas(en.get(titulo_en))
            if not v_en:
                continue
            base_en, reciente_en = v_en
            ratio = (reciente_en + 150.0) / (base_en + 150.0)  # +150: que un artículo pequeño no "se dispare" por ruido
            # sin visitas en español todavía: se estiman con lo que suele ser (≈ una octava parte de las de inglés)
            base_es = visitas_es.get(tema, 0.12 * base_en)
            base = base_es + PESO_EN_DEMANDA * base_en
            temas[tema] = {"base": round(base, 1), "reciente": round(base * ratio, 1), "ratio": round(ratio, 2)}
        if len(temas) < 30:
            raise RuntimeError(f"solo hay visitas de {len(temas)} temas")
        demanda.update(temas=temas, ts=time.time(),
                       mediana=round(statistics.median(d["base"] for d in temas.values()), 1))
        print(f"   ✅ {len(temas)} temas medidos en {time.time() - t0:.0f} s "
              f"({len(visitas_es)} con visitas en español).")
    except Exception as e:
        print(f"   [!] No se pudo actualizar la demanda ({str(e)[:120]}): se usa la última guardada.")
        if not demanda.get("temas"):
            return demanda
        demanda["ts"] = time.time() - (HORAS_DEMANDA - 3) * 3600  # se vuelve a intentar dentro de 3 h
    try:
        os.makedirs(os.path.dirname(RUTA_DEMANDA_LOCAL), exist_ok=True)
        _guardar_json(RUTA_DEMANDA if en_repo else RUTA_DEMANDA_LOCAL, demanda)
    except Exception as e:
        print(f"   [!] No se pudo guardar la demanda: {e}")
    return demanda


def imprimir_tendencias(demanda, maximo=8):
    moda = sorted(temas_de_moda(demanda).items(), key=lambda kv: -kv[1])[:maximo]
    if moda:
        print("   🔥 De moda ahora: " + ", ".join(f"{t} x{r:.1f}" for t, r in moda))
    elif (demanda or {}).get("temas"):
        print("   ℹ️ Hoy no hay ningún tema disparado: se elige por demanda habitual.")


# ============================================================
# DATOS REALES (Wikipedia): el guion se basa en hechos, no en la memoria de la IA
# ============================================================
# gpt-oss no se sabe los cómics al detalle: sin datos se inventa poderes y escenas (comprobado).
# Con un fragmento real del artículo (~650 tokens) el guion cuenta cosas que pasaron de verdad.

WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_API_ES = "https://es.wikipedia.org/w/api.php"
# Wikipedia pide que los bots se identifiquen. Opcional: pon en WIKI_CONTACTO la URL de tu canal (menos bloqueos 429).
WIKI_CONTACTO = ""
WIKI_HEADERS = {"User-Agent": f"ShortsDivulgacionBot/1.0 ({WIKI_CONTACTO or 'Shorts sobre comics y videojuegos'}) python-requests"}
# Caracteres de Wikipedia por guion (~1.750 tokens). Antes 2.600 y un solo fragmento elegido al azar: la IA no podía
# escoger lo más impactante y, si ese trozo era flojo, rellenaba. Con 7.000 cabe en el límite de Groq
# (prompt ~3.800 + respuesta 2.800 < 8.000 tokens/minuto).
MAX_CONTEXTO = 7000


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
    # ampliación del 2026-11-13 (comprobados ese día)
    "Invincible": "Invincible (character)", "Spawn": "Spawn (character)", "Rorschach": "Rorschach (character)",
    "John Stewart": "John Stewart (character)", "Guy Gardner": "Guy Gardner (character)",
    "Black Cat": "Black Cat (Marvel Comics)", "Beast": "Beast (Marvel Comics)", "Iceman": "Iceman (Marvel Comics)",
    "Elektra": "Elektra (character)", "Iron Fist": "Iron Fist (character)", "Abomination": "Abomination (character)",
    "Maestro": "Maestro (character)", "Electro": "Electro (Marvel Comics)", "Vulture": "Vulture (Marvel Comics)",
    "Lizard": "Lizard (character)", "Batgirl": "Barbara Gordon", "Homelander": "Homelander",
    "Omni-Man": "Omni-Man", "Hellboy": "Hellboy", "Soldier Boy": "Soldier Boy", "Billy Butcher": "Billy Butcher",
    "Wonder Man": "Wonder Man", "Old Man Logan": "Old Man Logan", "Red Hulk": "Red Hulk",
    "Spider-Man 2099": "Spider-Man 2099", "Spider-Man Noir": "Spider-Man Noir",
}
PALABRAS_PELEA = ("fight", "fought", "battle", "defeat", "kill", "duel", "clash", "beat")
# Párrafos donde "pasan cosas": de ahí salen los guiones que la gente ve hasta el final (no de la ficha técnica)
PALABRAS_DRAMA = ("kill", "died", "death", "dead", "destroy", "murder", "betray", "secret", "reveal", "transform",
                  "resurrect", "sacrific", "corrupt", "possess", "infect", "zombie", "insane", "torture", "revenge",
                  "defeat", "devour", "enslave", "apocalyp", "accident", "cancel", "banned", "lawsuit", "glitch",
                  "hidden", "easter egg", "originally", "scrapped", "cut from", "prototype", "inspired", "rumor",
                  "controvers", "leak", "delay", "crunch", "record", "bankrupt", "stolen", "curse", "clone")


def _wiki(params, intentos=5, api=None):
    for intento in range(intentos):
        respuesta = requests.get(api or WIKI_API, params={"format": "json", "formatversion": 2, **params},
                                 headers=WIKI_HEADERS, timeout=20)
        if respuesta.status_code == 429 and intento < intentos - 1:  # Wikipedia limita ráfagas: esperar y repetir
            try:
                espera = float(respuesta.headers.get("Retry-After", ""))
            except ValueError:
                espera = 4.0 * (intento + 1)
            time.sleep(min(30.0, max(2.0, espera) + 1.0))  # lo que pide Wikipedia (ha llegado a pedir 27 s)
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
    """Ventana de párrafos seguidos (el mismo artículo da vídeos distintos). Empieza más a menudo donde pasan
    cosas —muertes, traiciones, secretos, cancelaciones— que en los párrafos de trámite."""
    parrafos = [p.strip() for p in cuerpo.split("\n") if len(p.strip()) > 60] or [cuerpo]
    total = sum(len(p) for p in parrafos)
    if total <= maximo:
        return "\n".join(parrafos)
    validos = [i for i in range(len(parrafos)) if sum(len(p) for p in parrafos[i:]) >= min(maximo * 0.6, total)]
    inicio = 0
    if validos:
        pesos = [1 + sum(parrafos[i].lower().count(k) for k in PALABRAS_DRAMA) for i in validos]
        inicio = rng.choices(validos, weights=pesos, k=1)[0]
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
        print(f"   [!] Wikipedia no disponible ({str(e)[:80]}): sin datos reales no se escribe este tema.")
        return None, None
    clave = clave_personaje(personaje)
    usados = set()  # fragmentos ya contados de este tema (el historial guarda varios separados por "||")
    for v in videos:
        if v.get("wiki") and clave_personaje(v.get("personaje")) == clave:
            usados |= {normalizar_texto(x) for x in v["wiki"].split("||")}
    frescos = [f for f in fragmentos if normalizar_texto(f[0]) not in usados] or fragmentos

    def peso(fragmento):
        # Las secciones largas suelen ser las versiones/historias más famosas (= más visitas),
        # y las que tienen más "drama" dan mejores guiones que las de trámite
        texto_f = fragmento[1].lower()
        w = len(fragmento[1]) ** 0.6 * (1 + 0.4 * min(8, sum(texto_f.count(p) for p in PALABRAS_DRAMA)))
        if formato == "pelea_real":
            w *= 1 + sum(texto_f.count(p) for p in PALABRAS_PELEA)
        return w

    # Varios fragmentos (antes uno solo, al azar): la IA elige de ahí lo más impactante y, si una historia es corta,
    # tiene otras para hacer un "top" en vez de rellenar con inventos. La introducción siempre va: lo esencial.
    intro = _recorte_inicio(_secciones(_extracto(principal))[0][2], min(600, maximo // 4))
    presupuesto = maximo - len(intro)
    restantes, elegidos, usado = list(frescos), [], 0
    for cuota in ((0.6, 0.4) if len(restantes) > 1 else (1.0,)):
        f = rng.choices(restantes, weights=[peso(x) for x in restantes], k=1)[0]
        restantes.remove(f)
        trozo = _recorte_aleatorio(f[1], int(presupuesto * cuota))
        elegidos.append((f[0], trozo))
        usado += len(trozo)
    while restantes and presupuesto - usado > 700 and len(elegidos) < 6:  # sobró sitio: fragmentos cortos
        f = rng.choices(restantes, weights=[peso(x) for x in restantes], k=1)[0]
        restantes.remove(f)
        trozo = _recorte_aleatorio(f[1], presupuesto - usado)
        elegidos.append((f[0], trozo))
        usado += len(trozo)
    partes = [f"[{e}]\n{c}" for e, c in elegidos]
    if intro and not any(e.split(" — ")[-1] == "Introduction" for e, _ in elegidos):
        partes.insert(0, f"[{principal} — Introduction]\n{intro}")
    return "\n\n".join(partes), " || ".join(e for e, _ in elegidos)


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


def ejemplos_ganchos(videos, n=4):
    """Los ganchos del propio canal que más y que menos gente retuvieron, con su enganche real (% que no deslizó).
    Van en el prompt del guionista y en el del juez de ganchos: el canal aprende solo qué frases funcionan con SU
    público. Con pocos datos se usan los de GANCHOS_REFERENCIA."""
    reales = {}
    for v in videos:
        if (isinstance(v.get("enganche"), (int, float)) and v.get("escenas") and (v.get("views") or 0) >= 200
                and edad_horas(v) >= 48):
            reales[recortar(sin_asteriscos(v["escenas"][0]), 120)] = round(100 * v["enganche"])
    pares = sorted(((e, t) for t, e in reales.items()), reverse=True)
    if len(pares) < 16:
        pares = sorted(GANCHOS_REFERENCIA, reverse=True)
    return pares[:n] + pares[-n:]


def texto_ejemplos(videos):
    return "\n".join(f'  {e} %: "{t}"' for e, t in ejemplos_ganchos(videos))


def prompt_sistema(plan, videos):
    n = plan.get("n_escenas") or TOTAL_ESCENAS
    ejemplos = ("- Ganchos reales de este canal y el porcentaje de gente que NO deslizó (aprende de ellos):\n"
                + texto_ejemplos(videos) + "\n")
    return PROMPT_SISTEMA.format(canal=NOMBRE_CANAL, n=n, pen=n - 1, pmin=n * 12 - 6, pmax=n * 15,
                                 min_hechos=n - 2, ejemplos=ejemplos)


def construir_prompt_usuario(plan, videos, contexto):
    p = plan["personaje"]
    formato = info_formato(plan["formato"])
    nombre_corto = nombre_es(p)
    rival = nombre_es(plan["rival"]) if plan.get("rival") else ""
    partes = []
    if p in JUEGOS:
        partes.append(f"TEMA (videojuegos): {nombre_para_prompt(p)} — saga {JUEGOS[p][0]}")
    else:
        universo = universo_de(p)
        partes.append(f"PERSONAJE: {nombre_para_prompt(p)}" + (f" ({universo})" if universo else ""))
    if rival:
        partes.append(f"RIVAL: {nombre_para_prompt(plan['rival'])}")
    partes.append(f"FORMATO: {formato['nombre']}")
    partes.append("ENFOQUE: " + formato["guia"].format(p=nombre_corto, rival=rival or "su rival"))
    if plan.get("tendencia"):
        partes.append("ESTÁ DE MODA: mucha gente lo busca estos días. Si los DATOS explican por qué (un estreno, un "
                      "anuncio, un lanzamiento con su fecha), empieza por ahí; si no lo explican, no lo inventes.")
    if plan.get("secuela_de"):
        partes.append(f"ES LA PARTE {plan['parte']} de «{plan['secuela_de']}», que funcionó muy bien: mismo personaje y "
                      f"enfoque, pero otra historia u otros datos. titulo_youtube debe terminar en \"(Parte {plan['parte']})\".")
    ya = ya_contado_sobre(videos, p)
    if ya:
        partes.append(f"YA CONTADO SOBRE {nombre_corto.upper()} (no repitas estos hechos):\n" + "\n".join(f"- {x}" for x in ya))
    recientes = titulos_recientes(videos, excluir=p, maximo=6)
    if recientes:
        partes.append("ÚLTIMOS TÍTULOS DEL CANAL (no repitas su enfoque ni su estructura):\n" + "\n".join(f"- {t}" for t in recientes))
    partes.append("DATOS REALES (Wikipedia, en inglés). Elige de aquí lo más impactante y cuéntalo en español; todo lo "
                  "que afirmes tiene que estar aquí y cada escena lleva su cita copiada de aquí:\n<<<\n"
                  + contexto + "\n>>>")
    return "\n\n".join(partes)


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
                print(f"   ⏳ Límite de tokens por minuto de Groq: espero {espera:.0f} s.")
                await asyncio.sleep(espera + 1.0)
    raise ultimo_error


def imprimir_uso(respuesta):
    uso = getattr(respuesta, "usage", None)
    if not uso:
        return
    detalles = getattr(uso, "completion_tokens_details", None)
    razonamiento = getattr(detalles, "reasoning_tokens", None) if detalles else None
    extra = f" (razonamiento {razonamiento})" if razonamiento else ""
    print(f"   📊 Tokens: entrada {uso.prompt_tokens} · salida {uso.completion_tokens}{extra} · total {uso.total_tokens}")


PROMPT_VERIFICADOR = """Eres el verificador de datos y el editor de un canal de YouTube Shorts. Recibes unos DATOS (Wikipedia, en inglés), las ESCENAS de un guion en español (cada una con la CITA de los DATOS en la que dice basarse) y varios GANCHOS candidatos para abrir el vídeo.

1) ESCENAS. Para cada una decide si lo que afirma está en los DATOS (vale resumido, traducido o dicho con otras palabras).
- respaldada = false si afirma un hecho concreto (un suceso, una causa, un resultado, un objeto, un poder, un lugar, una fecha, una cifra o una persona) que no aparece en los DATOS, que los contradice, que mezcla dos historias distintas o que exagera lo que dicen (por ejemplo "robó" cuando los DATOS dicen "se inspiró en").
- respaldada = true si todo lo que afirma está en los DATOS, y también para lo que no es un hecho: opiniones, preguntas, remates, frases de transición ("pero lo peor vino después") y comparaciones en condicional ("ganaría", "podría") basadas en poderes o hazañas que sí están en los DATOS.
- motivo: máximo 12 palabras; si no está respaldada, di qué hecho es inventado.

2) GANCHOS. Para cada candidato:
- respaldado: el mismo criterio que para las escenas.
- nota de 1 a 10: cuánta gente dejaría de deslizar al oírlo en el primer segundo. Sube la nota si es un hecho concreto que sorprende incluso a un fan, se entiende al instante y nombra al personaje o juego por su nombre famoso. Bájala si es algo que todo el mundo sabe, si es vago o promete sin contar, si habla de premios, ventas, fechas o números de cómic, o si es largo o enrevesado.
Referencia real de este canal (gancho → porcentaje de gente que NO deslizó):
{ejemplos}"""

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
        "ganchos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"n": {"type": "integer"}, "respaldado": {"type": "boolean"}, "nota": {"type": "integer"}},
                "required": ["n", "respaldado", "nota"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["escenas", "ganchos"],
    "additionalProperties": False,
}


async def verificar_guion(datos, contexto, videos):
    """2.ª llamada: ¿lo que cuenta cada escena está en los DATOS? + nota de cada gancho candidato.
    Devuelve ({n.º de escena: motivo} de las no respaldadas, {índice de gancho: (respaldado, nota)}),
    o None si no se pudo verificar (entonces solo valen las escenas cuya cita aparece literal en los DATOS)."""
    if not VERIFICAR_HECHOS or not contexto:
        return None
    escenas = "\n".join(f"{n}. {sin_asteriscos(e['texto'])}\n   CITA: {e.get('cita') or '(ninguna)'}"
                        for n, e in enumerate(datos["escenas"], start=1))
    ganchos = "\n".join(f"{n}. {sin_asteriscos(g)}" for n, g in enumerate(datos["ganchos"], start=1))
    mensajes = [{"role": "system", "content": PROMPT_VERIFICADOR.format(ejemplos=texto_ejemplos(videos))},
                {"role": "user", "content": f"DATOS:\n<<<\n{contexto}\n>>>\n\nESCENAS:\n{escenas}\n\nGANCHOS:\n{ganchos}"}]
    try:
        respuesta, modelo = await pedir_a_groq(mensajes, [MODELO_GUION, MODELO_RESERVA], esquema=ESQUEMA_VERIFICACION,
                                               nombre="verificacion", max_tokens=MAX_TOKENS_VERIFICACION,
                                               temperatura=0.0)
        imprimir_uso(respuesta)
        resultado = extraer_json(respuesta.choices[0].message.content) or {}
    except Exception as e:
        print(f"   [!] No se pudo verificar con la IA (se exige la cita literal de cada escena): {str(e)[:160]}")
        return None
    total = len(datos["escenas"])
    malas, notas = {}, {}
    for x in resultado.get("escenas") or []:
        if isinstance(x, dict) and x.get("respaldada") is False and isinstance(x.get("n"), int) and 1 <= x["n"] <= total:
            malas[x["n"]] = recortar(limpiar_texto(x.get("motivo")), 120) or "no está en los DATOS"
    for x in resultado.get("ganchos") or []:
        if isinstance(x, dict) and isinstance(x.get("n"), int) and 1 <= x["n"] <= len(datos["ganchos"]):
            nota = x.get("nota") if isinstance(x.get("nota"), int) else 0
            notas[x["n"] - 1] = (x.get("respaldado") is not False, max(0, min(10, nota)))
    if modelo != MODELO_GUION and not datos["escenas"][-1].get("cita"):
        malas.pop(total, None)  # el modelo de reserva marca la pregunta final como "sin respaldo": no afirma nada
    return malas, notas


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


def opciones_de_pregunta(texto):
    """Las dos opciones de la pregunta final («¿Batman o Wolverine?», «¿Lo perdonarías: sí o no?») para la encuesta."""
    for pregunta in reversed(re.findall(r"¿([^¿?]+)\?", sin_asteriscos(texto))):
        m = re.search(r"(?:^|[:,;]\s*)([^:,;]+?)\s+[ou]\s+([^:,;]+)$", pregunta.strip())
        if m and all(1 <= len(x.split()) <= 3 for x in m.groups()):
            return [m.group(1).strip(), m.group(2).strip()]
    return []


def normalizar_guion(datos, plan):
    """Valida y arregla el JSON en local (evita repetir llamadas a la IA por fallos menores)."""
    if not isinstance(datos, dict):
        return None
    escenas = datos.get("escenas")
    n = plan.get("n_escenas") or TOTAL_ESCENAS
    if not isinstance(escenas, list) or len(escenas) < MIN_ESCENAS:
        return None
    if len(escenas) > n + 1:  # sobran: se conserva la última, que es la que lleva la pregunta final
        escenas = escenas[:n] + escenas[-1:]
    personaje = plan.get("personaje") or limpiar_texto(datos.get("personaje"))
    if not personaje:
        return None

    limpias = []
    for e in escenas:
        if not isinstance(e, dict):
            return None
        texto = re.sub(r"\s*\([^)]*\)", "", limpiar_texto(e.get("texto")))  # los paréntesis se leen mal en voz alta
        texto = limitar_resaltados(texto)
        if len(texto.split()) < 3:
            return None
        consultas = list(dict.fromkeys(sin_asteriscos(q) for q in (e.get("imagenes") or []) if sin_asteriscos(q)))
        if not consultas:
            consultas = [f"{personaje} comic art"]
        if len(consultas) < 2:
            consultas.append(f"{consultas[0]} comic panel")
        limpias.append({"texto": texto, "cita": limpiar_texto(e.get("cita")),
                        "imagenes": consultas[:MAX_IMAGENES_ESCENA]})

    # Ganchos candidatos: la escena 1 y sus formulaciones alternativas (el verificador elige el mejor)
    ganchos = [limpias[0]["texto"]]
    for g in list(datos.get("ganchos_alternativos") or []) + list((datos.get("ganchos") or [])[1:]):
        g = limitar_resaltados(re.sub(r"\s*\([^)]*\)", "", limpiar_texto(g)))
        if 5 <= len(g.split()) <= 18 and normalizar_texto(g) not in {normalizar_texto(x) for x in ganchos}:
            ganchos.append(g)
    opciones = [recortar(sin_asteriscos(o).strip(" ¿?¡!."), 24) for o in (datos.get("opciones") or [])
                if isinstance(o, str) and sin_asteriscos(o).strip(" ¿?¡!.")]
    if len(opciones) != 2 or any(len(o.split()) > 4 for o in opciones):
        opciones = opciones_de_pregunta(limpias[-1]["texto"])

    universo = universo_de(personaje) or "Marvel"
    titulo = sin_asteriscos(datos.get("titulo_youtube")).replace("<", "").replace(">", "")
    titulo = asegurar_nombre_en_titulo(titulo or f"Lo que nadie te contó de {nombre_es(personaje)}", personaje)
    if plan.get("parte") and f"(parte {plan['parte']})" not in titulo.lower():
        titulo = f"{titulo[:88].rstrip()} (Parte {plan['parte']})"
    rotulo = limpiar_texto(datos.get("titulo_pantalla")) or " ".join(sin_asteriscos(limpias[0]["texto"]).split()[:6])

    palabras = sum(len(e["texto"].split()) for e in limpias)
    if palabras > 135:
        print(f"   [!] Guion largo ({palabras} palabras): el vídeo durará más de ~45 s.")

    return {
        "personaje": personaje,
        "universo": universo,
        "tematica": plan.get("tematica") or tematica_de(personaje),
        "formato": plan.get("formato"),
        "rival": plan.get("rival"),
        "variantes": dict(plan.get("variantes") or {}),
        "titulo_youtube": titulo[:100],
        "titulo_pantalla": recortar(rotulo, 70),
        "descripcion_youtube": sin_asteriscos(datos.get("descripcion_youtube")).replace("<", "").replace(">", "")[:900],
        "fuente": recortar(sin_asteriscos(datos.get("fuente")), 120),
        "resumen": recortar(sin_asteriscos(datos.get("resumen")), 220),
        "ganchos": ganchos[:4],
        "opciones": opciones,
        "escenas": limpias,
    }


def rematar_guion(datos, plan):
    """Últimos retoques cuando el guion ya está comprobado: la coletilla del bucle y la encuesta del final."""
    escenas = datos["escenas"]
    gancho = escenas[0]["texto"].lstrip("*¡ ")
    final = escenas[-1]["texto"].rstrip()
    con_bucle = BUCLE and (plan.get("variantes") or {}).get("bucle", "si") == "si"
    ya_tiene = any(final.endswith(x) for x in PUENTES_BUCLE)
    if con_bucle and not ya_tiene and not gancho.startswith("¿"):  # "Y es que ¿y si...?" no suena bien
        escenas[-1]["texto"] = f"{final} {rng.choice(PUENTES_BUCLE)}"
    if len(datos.get("opciones") or []) != 2:
        datos["opciones"] = opciones_de_pregunta(final)
    return datos


def etiqueta_plan(plan):
    texto = f"{plan['personaje']} · {plan['formato']}" + (" · 🎮" if plan.get("tematica") == "videojuegos" else "")
    if plan.get("rival"):
        texto += f" vs {plan['rival']}"
    if plan.get("secuela_de"):
        texto += f" · Parte {plan['parte']}"
    if plan.get("tendencia"):
        texto += f" · 🔥 de moda x{plan['tendencia']}"
    if plan.get("exploracion"):
        texto += " · exploración"
    return texto


def _numeros(texto):
    """Cifras de un texto sin separadores: '1.500', '1,500' y '1 500' -> '1500'; '81 million' -> '81'.
    (Groq escribe los miles con espacio, como en español: sin esto '9 860' se leía como '9' y '860'.)"""
    cifras = re.findall(r"\d{1,3}(?:[   .,]\d{3})+(?!\d)|\d[\d.,]*\d|\d", str(texto or ""))
    return {re.sub(r"[   .,]", "", n).lstrip("0") or "0" for n in cifras}


def numeros_permitidos(datos, contexto, plan):
    """Cifras que el guion puede decir: las de los DATOS, las del nombre del tema y las cuentas 1-3 («3 versiones»)."""
    tema = datos.get("personaje") or ""
    permitidos = _numeros(contexto) | _numeros(tema) | _numeros(plan.get("parte")) | _numeros(plan.get("rival"))
    permitidos |= _numeros(nombre_es(tema)) | {"1", "2", "3"}
    if tema in JUEGOS:
        permitidos |= _numeros(JUEGOS[tema][0]) | _numeros(JUEGOS[tema][3])
    return permitidos


def cifras_fuera(texto, permitidos):
    """Números de un texto que no aparecen en los DATOS de Wikipedia. gpt-oss se inventa ventas, años y récords
    aunque se le prohíba (comprobado con Master Chief: '81 millones', '100 mil visitantes'...)."""
    return _numeros(sin_asteriscos(texto)) - permitidos


def _trios(tokens):
    return {tuple(tokens[i:i + 3]) for i in range(len(tokens) - 2)}


def cita_en_datos(cita, trios_datos):
    """¿La cita (4 palabras o más) está en los DATOS? Vale si al menos el 60 % de sus tríos de palabras seguidas
    aparecen tal cual: la IA a veces cambia una palabra o un tiempo verbal al copiar («sacrifice» → «sacrifices»)."""
    tokens = normalizar_texto(cita).split()
    if len(tokens) < 4:
        return False
    trios = _trios(tokens)
    return sum(1 for t in trios if t in trios_datos) / len(trios) >= 0.6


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
    'Hideo Miyazaki' cuando Wikipedia dice 'Hidetaka Miyazaki' (gpt-oss lo hacía a menudo).
    Devuelve {n.º de escena: aviso}."""
    if not contexto:
        return {}
    en_datos = defaultdict(set)
    for nombre, apellido in _NOMBRE_PROPIO.findall(contexto):
        en_datos[apellido].add(nombre)
    from difflib import SequenceMatcher
    errores = {}
    for n, e in enumerate(datos["escenas"], start=1):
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
                errores[n] = (f"el nombre «{nombre} {apellido}» está mal copiado (en los DATOS: "
                              f"{' / '.join(sorted(f'{r} {apellido}' for r in reales))})")
    return errores


NOTA_GANCHO_FLOJO = 5  # por debajo, se pide otro guion con un gancho mejor (si quedan intentos)


async def revisar_guion(datos, plan, contexto, trios_datos, videos):
    """Comprueba el guion contra los DATOS y lo arregla en local cuando se puede (sin gastar otra llamada):
    elige el mejor gancho respaldado, quita las escenas intermedias sin respaldo y deja la pregunta final sola si
    su remate no está en los DATOS. Devuelve la lista de avisos para pedir una reescritura (vacía = guion válido)."""
    escenas = datos["escenas"]
    total = len(escenas)
    permitidos = numeros_permitidos(datos, contexto, plan)
    malas = {}  # n.º de escena (desde 1) -> motivo
    for n, e in enumerate(escenas, start=1):
        fuera = cifras_fuera(e["texto"], permitidos)
        if fuera:
            malas[n] = f"la cifra {', '.join(sorted(fuera))} no aparece en los DATOS"
    for n, aviso in nombres_cambiados(datos, contexto).items():
        malas.setdefault(n, aviso)
    sin_cita = [n for n, e in enumerate(escenas, start=1) if n < total and not cita_en_datos(e.get("cita"), trios_datos)]

    veredicto = await verificar_guion(datos, contexto, videos)
    if veredicto is None:  # sin verificador: la prueba es que la cita esté de verdad en los DATOS
        notas = {}
        for n in sin_cita:
            malas.setdefault(n, "su cita no aparece en los DATOS")
    else:
        for n, motivo in veredicto[0].items():
            malas.setdefault(n, motivo)
        notas = veredicto[1]
    if malas:
        print("   [!] Sin respaldo en Wikipedia: " + "; ".join(f"escena {n}: {m}" for n, m in sorted(malas.items())) + ".")

    # --- gancho: el candidato respaldado con mejor nota (a igualdad, el original)
    candidatos = []
    for i, g in enumerate(datos["ganchos"]):
        respaldado, nota = notas.get(i, (i == 0, 5))
        if i == 0 and 1 in malas:
            respaldado = False
        if respaldado and not cifras_fuera(g, permitidos) and (i == 0 or veredicto is not None):
            candidatos.append((nota, -i, g))
    if candidatos:
        nota, menos_i, texto = max(candidatos)
        if menos_i != 0:
            print(f"   🎣 Gancho elegido (nota {nota}/10, mejor que el original): {sin_asteriscos(texto)}")
            escenas[0]["texto"] = texto
        elif veredicto is not None:
            print(f"   🎣 Gancho: nota {nota}/10.")
        datos["nota_gancho"] = nota
        malas.pop(1, None)
    else:
        malas.setdefault(1, "el gancho no está respaldado por los DATOS")

    # --- pregunta final: si su remate no está en los DATOS, se queda solo la pregunta (no afirma nada)
    if total in malas:
        preguntas = re.findall(r"¿[^¿?]+\?", escenas[-1]["texto"])
        if preguntas:
            escenas[-1].update(texto=preguntas[-1], cita="")
            malas.pop(total)

    # --- escenas intermedias sin respaldo: se quitan si aún queda un vídeo completo
    intermedias = sorted(n for n in malas if 1 < n < total)
    if intermedias and total - len(intermedias) >= MIN_ESCENAS:
        for n in reversed(intermedias):
            escenas.pop(n - 1)
            malas.pop(n)
        print(f"   ✂️ Quito {'la escena' if len(intermedias) == 1 else 'las escenas'} "
              f"{', '.join(map(str, intermedias))}: el resto está comprobado en Wikipedia.")

    # --- título y rótulo con cifras que no están en los DATOS: se rehacen a partir del gancho ya comprobado
    gancho = sin_asteriscos(escenas[0]["texto"])
    for campo in ("titulo_youtube", "titulo_pantalla"):
        if any(not (x.isdigit() and int(x) <= 10) for x in cifras_fuera(datos.get(campo), permitidos)):
            if campo == "titulo_youtube":
                datos[campo] = asegurar_nombre_en_titulo(recortar(gancho.rstrip(".!…"), 80), datos["personaje"])
            else:
                datos[campo] = " ".join(gancho.split()[:6]).upper().rstrip(".,:;…")
    if not malas:
        return []
    detalle = "; ".join(f"escena {n}: {m}" for n, m in sorted(malas.items()))
    return [f"Estas escenas cuentan cosas que NO están en los DATOS ({detalle}). Cámbialas por hechos que sí "
            f"aparezcan en los DATOS, aunque sean menos espectaculares (si hace falta, cambia de historia), y copia "
            f"en «cita» la frase exacta que los demuestra. Deja como están las escenas que no te señalo."]


async def generar_guion(plan, videos, contexto):
    base = [
        {"role": "system", "content": prompt_sistema(plan, videos)},
        {"role": "user", "content": construir_prompt_usuario(plan, videos, contexto)},
    ]
    trios_datos = _trios(normalizar_texto(contexto).split())
    mensajes = base
    mejor = None  # guion ya comprobado pero con el gancho flojo: se usa si el siguiente intento no lo mejora
    for intento in range(1, INTENTOS_GUION + 1):
        print(f"\n🧠 GENERANDO GUION [{etiqueta_plan(plan)}] — intento {intento}/{INTENTOS_GUION}")
        try:
            respuesta, _ = await pedir_a_groq(mensajes, [MODELO_GUION])
            imprimir_uso(respuesta)
            contenido = respuesta.choices[0].message.content
            datos = normalizar_guion(extraer_json(contenido), plan)
        except Exception as e:
            print(f"   [!] Error en la llamada de guion: {str(e)[:300]}")
            await asyncio.sleep(3 * intento)
            continue
        if not datos:
            print("   [!] El guion llegó incompleto; reintentando.")
            mensajes = base
            continue
        avisos = await revisar_guion(datos, plan, contexto, trios_datos, videos)
        if not avisos:
            nota = datos.get("nota_gancho", NOTA_GANCHO_FLOJO)
            if mejor is None or nota > mejor.get("nota_gancho", 0):
                mejor = datos
            if nota >= NOTA_GANCHO_FLOJO or intento == INTENTOS_GUION:
                break
            print(f"   [!] Gancho flojo (nota {nota}/10): pido otro guion con un gancho más fuerte.")
            avisos = [f"El guion es correcto, pero el gancho es flojo (nota {nota} de 10): casi todos deslizarían. "
                      f"Busca en los DATOS un hecho más extremo o sorprendente para abrir (si hace falta, cambia de "
                      f"historia) y escríbelo en una frase concreta, con el nombre del personaje o juego."]
        mensajes = base + [
            {"role": "assistant", "content": contenido},
            {"role": "user", "content": " ".join(avisos) + " Reescribe el guion completo con el mismo JSON."},
        ]
    if mejor:
        return rematar_guion(mejor, plan)
    print("   [!] Ningún guion pasó la comprobación de datos: no se publica nada inventado.")
    return None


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
                   "joker", "riddler", "catwoman", "supergirl", "cyborg", "lobo", "drax", "hela", "loki", "thor",
                   "beast", "bestia", "maestro", "lizard", "lagarto", "vulture", "buitre", "electro", "spawn",
                   "invincible", "iceman", "black cat", "gata negra", "abomination", "batgirl"}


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
