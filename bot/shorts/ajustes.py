"""Ajustes del sistema v6: juegos y datos reales con vídeo oficial, sin guiones ni imágenes de IA."""

import os

from bot.config import DIR_ASSETS

VERSION = "v6"   # se guarda en el historial para comparar con --stats

# ---- Vídeo ----
ANCHO, ALTO, FPS = 1080, 1920, 30
CRF = 20
DURACION_MIN, DURACION_MAX = 12.0, 58.0   # fuera de aquí el vídeo no se publica

# ---- Voz ----
# Siempre una voz nativa de un solo idioma. Las "Multilingual" deciden el idioma en cada frase: la anterior
# (it-IT-Giuseppe) leía el español con acento italiano (docs/decisiones.md).
VOZ = "es-MX-JorgeNeural"
VELOCIDAD_VOZ = "+12%"

# ---- Rutas ----
DIR_EMOJIS = os.path.join(DIR_ASSETS, "emojis")
RUTA_JUEGOS_RESERVA = os.path.join(DIR_ASSETS, "datos", "juegos_conocidos.json")   # si SteamSpy no responde
DIR_TRABAJO = os.path.join("cache", "v6")

# ---- Formatos: peso inicial; luego lo ajustan las visitas (bot/shorts/plan.py) ----
FORMATOS = {
    "adivina_pixel": 3.0,
    "adivina_zoom": 2.0,
    "duelo_jugadores": 2.5,
    "duelo_nota": 2.0,
    "emojis": 2.0,
    "ofertas": 1.8,
    "pc_malo": 2.0,
    "gratis_siempre": 1.6,
    "joyas": 1.5,
    # "gratis_epic" no se sortea: sale solo cuando hay un juego de pago regalado que no se ha contado
}
FAMILIA = {"adivina_pixel": "adivina", "adivina_zoom": "adivina", "duelo_jugadores": "duelo", "duelo_nota": "duelo",
           "ofertas": "lista", "pc_malo": "lista", "gratis_siempre": "lista", "joyas": "lista", "gratis_epic": "lista"}
# carpeta de assets/musica para cada familia
MUSICA = {"adivina": "retos", "emojis": "retos", "duelo": "duelos", "lista": "listas"}
RONDAS = 5
JUEGOS_LISTA = 3
# la voz se sortea en los juegos (en las listas siempre va)
VARIANTES = {"voz": {"si": 1.5, "no": 1.0}}
PROB_EXPLORACION = 0.15
MEMORIA_JUEGOS = 45        # vídeos que tienen que pasar para repetir un juego en la misma familia
INTENTOS_FORMATO = 4

# ---- Filtro de contenido de Steam (content_descriptors) ----
# 1 = desnudez ocasional, 3 = solo adultos, 4 = desnudez frecuente
DESCRIPTORES_VETADOS = {1, 3, 4}
# etiquetas de la comunidad: contenido sexual, desnudez, NSFW, hentai, citas
ETIQUETAS_VETADAS = {12095, 6650, 24904, 9130, 9551}
# juegazos con el aviso 1 cuyos tráileres oficiales son aptos: Cyberpunk 2077, The Witcher 3, Baldur's Gate 3
PERMITIDOS = {1091500, 292030, 1086940}

# ---- Juegos que reconoce casi cualquiera (id de Steam), para los niveles fáciles y los duelos ----
ICONICOS = {
    730, 570, 578080, 440, 105600, 252490, 4000, 1172470, 1091500, 1174180, 271590, 3240220, 1245620, 413150, 945360,
    1097150, 252950, 292030, 489830, 377160, 367520, 268910, 391540, 2050650, 883710, 1196590, 374320, 814380, 990080,
    1593500, 1817070, 1888930, 620, 550, 220, 381210, 739630, 1172620, 1966720, 1623730, 553850, 1086940, 1237320, 584400,
    3590, 322170, 264710, 242760, 648800, 239140, 782330, 379720, 976310, 1971870, 1364780, 1778820, 1551360, 812140,
    552520, 220240, 203160, 477160, 424840, 319510, 1721470, 1145360, 504230, 346110, 275850, 1426210, 238320, 731490,
    227300, 813780, 678950, 454650, 349040, 582010, 208650, 200260, 2358720, 1030300, 960090, 1794680, 892970,
}
