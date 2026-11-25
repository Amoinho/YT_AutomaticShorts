# -*- coding: utf-8 -*-
"""Configuración global: claves, modelos, parámetros del vídeo, probabilidades del planificador y rutas."""

import os
import random


# ---- Rutas ----
# Raíz del proyecto (este archivo está en bot/). El bot hace chdir aquí al arrancar, así que las rutas
# relativas de abajo (historial/, cache/, videos/) siempre se resuelven desde la raíz.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR_ASSETS = os.path.join(BASE_DIR, "assets")
DIR_FUENTES = os.path.join(DIR_ASSETS, "fuentes")
DIR_MASCOTA = os.path.join(DIR_ASSETS, "mascota")
DIR_MUSICA = os.path.join(DIR_ASSETS, "musica")       # música libre de derechos (se elige una al azar)
DIR_SFX = os.path.join(DIR_ASSETS, "sfx")             # efectos de sonido (whooshes e impactos)
DIR_CREDENCIALES = os.path.join(BASE_DIR, "credenciales")
RUTA_TOKEN_YOUTUBE = os.path.join(DIR_CREDENCIALES, "token_youtube.pickle")
RUTA_CLIENT_SECRETS = os.path.join(DIR_CREDENCIALES, "client_secrets.json")
DIR_CACHE = "cache"     # temporales de cada ejecución (audios, imágenes, PNG de subtítulos)
DIR_VIDEOS = "videos"   # vídeos renderizados

# ---- IA (Groq) ----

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

# ---- Publicación programada (ver bot/calendario.py) ----
# GitHub arranca los cron con 3-9 h de retraso y a veces se salta alguno (nov-2026: días con 2 vídeos y días con 4).
# El vídeo se sube en privado con hora de publicación y YouTube lo hace público a la hora exacta: mediodía, tarde y
# noche de México (UTC-6, sin cambio de hora), que es la tarde-noche de Argentina y Chile. Nunca dos a la vez.
PROGRAMAR_PUBLICACION = True
HORAS_PUBLICACION_UTC = ("18:30", "23:00", "02:30")   # 12:30, 17:00 y 20:30 en Ciudad de México
MARGEN_PUBLICACION_MIN = 20                            # minutos mínimos entre la subida y la publicación
HORIZONTE_PUBLICACION_H = 24                           # se mantienen con vídeo las horas de las próximas 24 h

RUTA_LOG = "historial/historial_friki.txt"     # historial legible: fuente de verdad (se sube a git)
RUTA_ARCHIVO = "historial/historial_antiguo.txt"  # opcional: vídeos antiguos (solo lectura, para aprender)
RUTA_STATS = "historial/estadisticas.json"     # visitas por vídeo (si se borra, se vuelve a descargar)
RUTA_ULTIMO_GUION = "cache/ultimo_guion.json"
RUTA_DEMANDA = "historial/demanda.json"        # visitas de Wikipedia por tema (se sube a git: se calcula 1 vez al día)
RUTA_DEMANDA_LOCAL = "cache/demanda.json"      # la misma, en las pruebas en local (no ensucia el repositorio)

rng = random.SystemRandom()
