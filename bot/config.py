"""Configuración del bot."""

import os
import random


# ---- Rutas ----
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR_ASSETS = os.path.join(BASE_DIR, "assets")
DIR_FUENTES = os.path.join(DIR_ASSETS, "fuentes")
DIR_MASCOTA = os.path.join(DIR_ASSETS, "mascota")
DIR_MUSICA = os.path.join(DIR_ASSETS, "musica")
DIR_SFX = os.path.join(DIR_ASSETS, "sfx")
DIR_CREDENCIALES = os.path.join(BASE_DIR, "credenciales")
RUTA_CLIENT_SECRETS = os.path.join(DIR_CREDENCIALES, "client_secrets.json")
DIR_CACHE = "cache"
DIR_VIDEOS = "videos"


# ---- Claves ----
# Vienen de variables de entorno: Secrets en GitHub Actions, .env en local (ver .env.example)
def _cargar_env(ruta=os.path.join(BASE_DIR, ".env")):
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


_cargar_env()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")  # opcional
DATABASE_URL = os.getenv("DATABASE_URL", "")
# en Actions el token llega en YOUTUBE_TOKEN; en local se lee de aquí (scripts/obtener_token.py)
RUTA_TOKEN_YOUTUBE = os.path.join(DIR_CREDENCIALES, "token_youtube.json")

# ---- IA (Groq) ----
MODELO_GUION = os.getenv("MODELO_GUION", "openai/gpt-oss-120b")
# para la verificación cuando el principal se queda sin tokens por minuto
MODELO_RESERVA = "openai/gpt-oss-20b"
# con "medium" gasta ~3.000 tokens más por guion y no escribe mejor
ESFUERZO_RAZONAMIENTO = os.getenv("ESFUERZO_RAZONAMIENTO", "low")
MAX_TOKENS_GUION = 2800
INTENTOS_GUION = 3
INTENTOS_TEMA = 3
# sin verificar, el modelo se inventa historias aunque el prompt lo prohíba
VERIFICAR_HECHOS = True
MAX_TOKENS_VERIFICACION = 1100

SCOPES_YOUTUBE = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

NOMBRE_CANAL = "BrucePingüin"  # solo si falla leer el nombre real
# subirla al cambiar el montaje para poder comparar versiones con --stats
VERSION_MONTAJE = "v5"
# multilingüe porque da marcas de tiempo por palabra (karaoke). Si se cambia, mejor es-MX que es-ES
VOZ_TTS = "it-IT-GiuseppeMultilingualNeural"
VELOCIDAD_TTS = 10
AJUSTE_VELOCIDAD_GANCHO, AJUSTE_VELOCIDAD_FINAL = +4, -5
# filtros de FFmpeg; no cambian la duración, así que el karaoke sigue cuadrando
TRATAR_VOZ = True
CADENA_VOZ = ",".join([
    "highpass=f=75",
    "equalizer=f=140:width_type=o:width=1.2:g=2.5",
    "equalizer=f=320:width_type=o:width=1:g=-2.5",           # quita el sonido 'de caja'
    "equalizer=f=3200:width_type=o:width=1.4:g=3",           # presencia, para el móvil
    "equalizer=f=9000:width_type=o:width=1.5:g=1.5",
    "deesser=i=0.4",
    "acompressor=threshold=-26dB:ratio=4:attack=3:release=60:makeup=9dB:knee=4",
    "volume=6dB",
    "alimiter=limit=0.89:attack=2:release=50:level=disabled",
])

ANCHO, ALTO, FPS = 720, 1280, 30
FUENTE_W, FUENTE_H = 900, 1600      # más grandes que el vídeo para el zoom
TOTAL_ESCENAS = 7
MIN_ESCENAS = 5
MOSTRAR_ROTULO = True
DURACION_ROTULO, FUNDIDO_ROTULO = 3.5, 0.4
# coletilla al final que enlaza con el gancho cuando el Short se repite. La IA no la escribía bien
BUCLE = True
PUENTES_BUCLE = ["Y es que", "Porque", "Y ojo, porque", "Y recuerda que"]
SEG_POR_IMAGEN = 1.8
MAX_IMAGENES_ESCENA = 4
Y_ROTULO, ALTO_ROTULO = 95, 230
ZOOM_CORTE, DUR_ZOOM_CORTE = 0.14, 0.22
COLA_VOZ, COLA_VOZ_FINAL = 0.12, 0.08

PROB_VIDEOJUEGOS = 0.35
MIN_VIDEOS_TEMATICA = 4
PROB_NICHO = 0.10
PROB_EXPLORACION = 0.15
PROB_SECUELA = 0.20
COOLDOWN_PERSONAJE = 9     # 3 días
HORAS_MIN_STATS = 36
MIN_VIDEOS_STATS = 8
# enganche = engagedViews / views. Predice las visitas mejor que el % visto (docs/decisiones.md)
PESO_ENGANCHE = 2.5

# ---- Test A/B: cada vídeo sortea una opción de cada grupo (pesos iniciales) ----
ESCENAS_POR_LARGO = {"corto": 6, "medio": 7, "largo": 8}
VARIANTES = {
    "largo": {"corto": 0.8, "medio": 2.0, "largo": 1.6},
    "cta": {"encuesta": 1.5, "encuesta_sub": 1.5, "nada": 0.6},
    "bucle": {"si": 1.5, "no": 1.0},
}

# ---- Demanda y tendencias (visitas de Wikipedia) ----
DEMANDA = True
HORAS_DEMANDA = 20
PESO_EN_DEMANDA = 0.15        # una visita de en.wikipedia frente a una de es.wikipedia
UMBRAL_TENDENCIA = 1.6
MIN_VISITAS_TENDENCIA = 250   # los artículos pequeños bailan mucho
PROB_TENDENCIA = 0.4
COOLDOWN_TENDENCIA = 3
DESCUBRIR_JUEGOS = True
DIAS_JUEGO_DESCUBIERTO = 10

# ---- Publicación programada (bot/calendario.py) ----
PROGRAMAR_PUBLICACION = True
HORAS_PUBLICACION_UTC = ("18:30", "23:00", "02:30")   # 12:30, 17:00 y 20:30 en México
MARGEN_PUBLICACION_MIN = 20
HORIZONTE_PUBLICACION_H = 24

RUTA_ULTIMO_GUION = "cache/ultimo_guion.json"

rng = random.SystemRandom()
