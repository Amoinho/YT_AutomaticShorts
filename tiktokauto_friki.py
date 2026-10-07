import os
import json
import asyncio
import urllib.parse
import requests
import random
import hashlib
import edge_tts
import textwrap
import re
import math

from PIL import (
    Image,
    ImageDraw,
    ImageFont,
    ImageFilter
)

from groq import Groq

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip,
    AudioFileClip,
    concatenate_videoclips,
    CompositeVideoClip,
    CompositeAudioClip
)


# ============================================================
# CONFIGURACIÓN
# ============================================================

GROQ_API_KEY = os.getenv(
    "GROQ_API_KEY",
    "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"
)

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"


# ============================================================
# ESTRUCTURA DEL SHORT
# ============================================================

TOTAL_ESCENAS = 6


# ============================================================
# CARPETAS
# ============================================================

os.makedirs(
    "historial",
    exist_ok=True
)

os.makedirs(
    "cache",
    exist_ok=True
)

os.makedirs(
    "video",
    exist_ok=True
)

os.makedirs(
    "musica_libre",
    exist_ok=True
)


# ============================================================
# TEXTO
# ============================================================

def normalizar_texto(texto):

    if not texto:
        return ""

    texto = str(texto).lower()

    reemplazos = {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
        "ñ": "n"
    }

    for a, b in reemplazos.items():
        texto = texto.replace(a, b)

    texto = re.sub(
        r"[^a-z0-9\s]",
        " ",
        texto
    )

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def limpiar_texto(texto):

    if not texto:
        return ""

    texto = str(texto)

    texto = re.sub(
        r"\s+",
        " ",
        texto
    )

    return texto.strip()


def palabras_importantes(texto):

    texto = normalizar_texto(
        texto
    )

    ignorar = {
        "the", "and", "for", "with", "from",
        "this", "that", "they", "them", "their",
        "comic", "comics", "comicbook", "book", "books",
        "art", "artwork", "illustration", "illustrations",
        "image", "images", "picture", "pictures",
        "character", "characters",
        "official", "promo", "promotional",
        "marvel", "dc",
        "superhero", "superheroes",
        "hero", "heroes", "villain", "villains",
        "wallpaper", "wallpapers", "hd", "4k"
    }

    resultado = []

    for palabra in texto.split():
        if len(palabra) < 3:
            continue
        if palabra in ignorar:
            continue
        if palabra not in resultado:
            resultado.append(palabra)

    return resultado


# ============================================================
# HISTORIAL
# ============================================================

def cargar_historial():

    ruta = "historial/historial_friki.txt"

    if not os.path.exists(ruta):
        return ""

    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"[!] Error leyendo historial: {e}")
        return ""


def extraer_personajes_historial(historial):

    personajes = []

    if not historial:
        return personajes

    for linea in historial.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if " - " in linea:
            personaje = linea.split(" - ", 1)[0].strip()
            if personaje:
                personajes.append(personaje)

    return personajes


# ============================================================
# MÚSICA
# ============================================================

EXTENSIONES_MUSICA = {
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"
}


def obtener_musica_libre():

    archivos = []

    if not os.path.exists("musica_libre"):
        return None

    for nombre in os.listdir("musica_libre"):
        ruta = os.path.join("musica_libre", nombre)
        if not os.path.isfile(ruta):
            continue

        extension = os.path.splitext(nombre)[1].lower()

        if extension in EXTENSIONES_MUSICA:
            archivos.append(ruta)

    if not archivos:
        print("   ℹ️ No hay música en 'musica_libre/'.")
        print("   ℹ️ El vídeo se generará sin música para evitar copyright.")
        return None

    random.shuffle(archivos)
    seleccionada = archivos[0]

    print("   🎵 Música libre seleccionada:")
    print("      " + os.path.basename(seleccionada))

    return seleccionada


# ============================================================
# YOUTUBE
# ============================================================

def subir_a_youtube(ruta_video, titulo, descripcion):

    try:
        import pickle
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
    except ImportError:
        print("[!] Faltan librerías de YouTube.")
        return False

    SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
    credentials = None

    if os.path.exists("token_youtube.pickle"):
        with open("token_youtube.pickle", "rb") as f:
            credentials = pickle.load(f)

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            if not os.path.exists("client_secrets.json"):
                print("[!] Falta client_secrets.json")
                return False

            flow = InstalledAppFlow.from_client_secrets_file(
                "client_secrets.json",
                SCOPES
            )
            credentials = flow.run_local_server(port=0)

        with open("token_youtube.pickle", "wb") as f:
            pickle.dump(credentials, f)

    youtube = build("youtube", "v3", credentials=credentials)

    try:
        print("   [+] Subiendo a YouTube...")

        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": titulo,
                    "description": (
                        descripcion
                        + "\n\n"
                        + "#Shorts #Marvel #DC "
                        + "#Comics #Curiosidades"
                    ),
                    "categoryId": "24"
                },
                "status": {
                    "privacyStatus": "public",
                    "selfDeclaredMadeForKids": False
                }
            },
            media_body=MediaFileUpload(
                ruta_video,
                chunksize=-1,
                resumable=True
            )
        )

        response = request.execute()
        print("🎉 ¡PUBLICADO EN YOUTUBE!")
        print("https://youtube.com/shorts/" + response["id"])
        return True

    except Exception as e:
        print(f"   [!] Error YouTube: {e}")
        return False


# ============================================================
# IMÁGENES
# ============================================================

def imagen_valida(ruta):
    try:
        with Image.open(ruta) as img:
            img.load()
            if img.width < 250:
                return False
            if img.height < 250:
                return False
            if img.width * img.height < 100000:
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


# ============================================================
# CALIDAD BÁSICA
# ============================================================

def calcular_bordes(img):
    try:
        gris = img.convert("L").resize((120, 120))
        bordes = gris.filter(ImageFilter.FIND_EDGES)
        datos = list(bordes.getdata())
        if not datos:
            return 0
        return sum(datos) / len(datos)
    except Exception:
        return 0


def porcentaje_negro(img):
    try:
        mini = img.resize((80, 80)).convert("RGB")
        datos = list(mini.getdata())
        if not datos:
            return 0
        negros = sum(1 for r, g, b in datos if (0.299 * r + 0.587 * g + 0.114 * b) < 22)
        return negros / len(datos)
    except Exception:
        return 0


# ============================================================
# RECORTE INTELIGENTE
# ============================================================

def recorte_inteligente(img, objetivo_ancho=720, objetivo_alto=1280):

    ancho, alto = img.size
    ratio_objetivo = objetivo_ancho / objetivo_alto
    ratio_actual = ancho / alto

    # Ya es vertical
    if ratio_actual <= ratio_objetivo:
        nuevo_alto = int(ancho / ratio_objetivo)
        if nuevo_alto >= alto:
            return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

        centro_y = alto // 2
        posiciones = [
            0,
            max(0, centro_y - nuevo_alto // 2),
            max(0, alto - nuevo_alto)
        ]

        mejor = None
        mejor_score = -999999

        for y in posiciones:
            y = min(y, alto - nuevo_alto)
            recorte = img.crop((0, y, ancho, y + nuevo_alto))
            score = calcular_bordes(recorte) - (porcentaje_negro(recorte) * 60)
            if score > mejor_score:
                mejor_score = score
                mejor = recorte

        return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    # Es horizontal
    nuevo_ancho = int(alto * ratio_objetivo)
    if nuevo_ancho >= ancho:
        return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    margen = ancho - nuevo_ancho
    posiciones = [
        0, int(margen * 0.12), int(margen * 0.25), int(margen * 0.38),
        int(margen * 0.50), int(margen * 0.62), int(margen * 0.75),
        int(margen * 0.88), margen
    ]

    mejor = None
    mejor_score = -999999

    for x in posiciones:
        x = int(max(0, min(x, margen)))
        recorte = img.crop((x, 0, x + nuevo_ancho, alto))
        
        bordes = calcular_bordes(recorte)
        negros = porcentaje_negro(recorte)
        score = bordes - negros * 55

        if bordes < 5:
            score -= 30

        if score > mejor_score:
            mejor_score = score
            mejor = recorte

    if mejor is None:
        mejor = img.crop((margen // 2, 0, margen // 2 + nuevo_ancho, alto))

    return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)


# ============================================================
# PREPARAR IMAGEN
# ============================================================

def preparar_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        if img.width < 250 or img.height < 250:
            return False

        final = recorte_inteligente(img, 720, 1280)
        final.save(ruta, "JPEG", quality=95)
        return True
    except Exception as e:
        print(f"   [!] Error preparando imagen: {e}")
        return False


# ============================================================
# PUNTUAR IMAGEN
# ============================================================

def puntuacion_imagen(resultado, personaje, tema_visual, consulta, es_apertura=False):

    texto = " ".join(
        str(resultado.get(campo, ""))
        for campo in ["title", "url", "source", "image", "thumbnail"]
    )

    texto = normalizar_texto(texto)
    personaje_norm = normalizar_texto(personaje)
    consulta_norm = normalizar_texto(consulta)

    score = 0

    if personaje_norm in texto:
        score += 65

    for palabra in palabras_importantes(personaje):
        if palabra in texto:
            score += 12

    for palabra in palabras_importantes(tema_visual):
        if palabra in texto:
            score += 8

    for palabra in palabras_importantes(consulta):
        if palabra in texto:
            score += 3

    buenos = [
        "official", "artwork", "illustration", "comic art", "comic", "poster",
        "promotional", "promo", "movie still", "film still", "scene",
        "concept art", "character art", "screencap"
    ]

    for palabra in buenos:
        if palabra in texto:
            score += 7

    if es_apertura:
        apertura_buena = [
            "portrait", "full body", "fullbody", "character", "official",
            "artwork", "illustration", "poster", "promotional", "iconic",
            "movie still", "film still"
        ]
        for palabra in apertura_buena:
            if palabra in texto:
                score += 8
        if "group" in texto:
            score -= 30
        if "team" in texto:
            score -= 20

    malas = [
        "phone", "smartphone", "screenshot", "screen shot", "comic store",
        "comic shop", "shelf", "shelves", "person holding", "holding comic",
        "bookstore", "store", "shopping", "advertisement", "advertising",
        "banner", "tracking", "restaurant", "hotel", "football", "soccer",
        "basketball", "hockey", "calendar", "schedule", "weather"
    ]

    for palabra in malas:
        if palabra in texto:
            score -= 30

    if any(palabra in consulta_norm for palabra in ["movie", "film", "scene", "actor", "live action"]):
        if ("movie still" in texto or "film still" in texto or "scene" in texto or "screencap" in texto):
            score += 20

    return score


# ============================================================
# CONSULTAS PARA LA APERTURA
# ============================================================

def crear_consultas_apertura(personaje):
    personaje = limpiar_texto(personaje)
    return [
        f'"{personaje}" official character portrait',
        f'"{personaje}" official character art',
        f'"{personaje}" full body character',
        f'"{personaje}" full body artwork',
        f'"{personaje}" comic character art',
        f'"{personaje}" movie still character',
        f'"{personaje}" film still',
        f'"{personaje}" promotional image',
        f'"{personaje}" iconic pose',
        f'"{personaje}" official poster'
    ]


# ============================================================
# CONSULTAS PARA CURIOSIDADES
# ============================================================

def crear_consultas_curiosidad(personaje, tema_visual, escena):
    personaje = limpiar_texto(personaje)
    tema_visual = limpiar_texto(tema_visual)
    busqueda = limpiar_texto(escena.get("busqueda_internet", ""))
    consultas = []

    if tema_visual:
        consultas.extend([
            f'"{personaje}" "{tema_visual}"',
            f'"{personaje}" {tema_visual} official',
            f'"{personaje}" {tema_visual} artwork',
            f'"{personaje}" {tema_visual} comic',
            f'"{personaje}" {tema_visual} movie still',
            f'"{personaje}" {tema_visual} illustration'
        ])

    if busqueda:
        consultas.extend([
            f'"{personaje}" {busqueda}',
            f'"{personaje}" {busqueda} artwork',
            f'"{personaje}" {busqueda} comic art',
            f'"{personaje}" {busqueda} movie still'
        ])

    consultas.append(f'"{personaje}" character artwork')

    resultado = []
    vistas = set()

    for consulta in consultas:
        clave = normalizar_texto(consulta)
        if clave and clave not in vistas:
            vistas.add(clave)
            resultado.append(consulta)

    return resultado


# ============================================================
# BUSCAR IMAGEN
# ============================================================

async def buscar_imagen(personaje, escena, ruta_destino, hashes_usados, urls_usadas, es_apertura=False):

    tema_visual = escena.get("tema_visual", "")
    if es_apertura:
        consultas = crear_consultas_apertura(personaje)
    else:
        consultas = crear_consultas_curiosidad(personaje, tema_visual, escena)

    print("\n   🔎 BUSCANDO IMAGEN")
    if tema_visual:
        print("   🎯 Tema visual: " + tema_visual)

    candidatos = []

    for numero, consulta in enumerate(consultas, start=1):
        try:
            await asyncio.sleep(0.65)
            buscador = DDGS()

            try:
                resultados = list(buscador.images(consulta, region="us-en", safesearch="off", max_results=30, backend="bing"))
            except TypeError:
                resultados = list(buscador.images(consulta, max_results=30))

            print(f"   [+] Búsqueda {numero}: {len(resultados)} resultados")

            for resultado in resultados:
                url = resultado.get("image")
                if not url or url in urls_usadas:
                    continue

                score = puntuacion_imagen(resultado, personaje, tema_visual, consulta, es_apertura)
                candidatos.append((score, resultado, consulta))

        except Exception as e:
            print(f"   [!] Error búsqueda: {e}")

    candidatos.sort(key=lambda item: item[0], reverse=True)
    print(f"   [+] Candidatos totales: {len(candidatos)}")

    minimo_score = 45 if es_apertura else 18
    probados = 0

    for score, resultado, consulta in candidatos:
        if probados >= 80:
            break
        if score < minimo_score:
            continue

        probados += 1
        url = resultado.get("image")
        if not url:
            continue

        try:
            print(f"   [>] Probando score={score}: {str(resultado.get('title', ''))[:100]}")
            respuesta = requests.get(
                url,
                headers={
                    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
                    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                    "Referer": "https://www.bing.com/"
                },
                timeout=12,
                allow_redirects=True
            )

            if respuesta.status_code != 200 or len(respuesta.content) < 7000:
                continue

            with open(ruta_destino, "wb") as f:
                f.write(respuesta.content)

            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino):
                continue

            hash_actual = hash_imagen(ruta_destino)
            if not hash_actual:
                continue
            if hash_actual in hashes_usados:
                print("      [-] Imagen repetida.")
                continue

            hashes_usados.add(hash_actual)
            urls_usadas.add(url)
            print("   ✅ IMAGEN ACEPTADA")
            print(f"      Score: {score}")
            print("      Consulta: " + consulta)
            return True

        except Exception as e:
            print(f"      [-] Error imagen: {e}")
            continue

    print("   ❌ No se encontró imagen web suficientemente relacionada.")
    return False


# ============================================================
# IA COMO ÚLTIMO RECURSO
# ============================================================

async def generar_imagen_ia(personaje, escena, ruta_destino, hashes_usados, es_apertura=False):

    tema_visual = limpiar_texto(escena.get("tema_visual", ""))
    prompt = limpiar_texto(escena.get("prompt_emergencia", ""))

    if es_apertura:
        prompt_final = (
            f"Vertical 9:16 professional character artwork of {personaje}. "
            f"{tema_visual}. {prompt}. "
            f"The main subject is clearly {personaje}. "
            "Large character. Centered or naturally composed. "
            "Face and costume clearly visible. Three-quarter body or full body. "
            "Professional Marvel or DC style promotional artwork. "
            "No huge empty black area. No character cut off at the edge. "
            "No screenshot. No smartphone photograph. "
            "No person holding a comic. No comic store. No random characters."
        )
    else:
        prompt_final = (
            f"Vertical 9:16 professional superhero artwork. "
            f"The main character is {personaje}. "
            f"Visual subject: {tema_visual}. {prompt}. "
            "The image must visually represent the specific fact being discussed. "
            "The character and important object or action must be clearly visible. "
            "Professional comic, promotional, cinematic or concept artwork. "
            "No generic landscape. No unrelated people. "
        )

    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt_final) + "?width=720&height=1280&nologo=true&model=flux"

    for intento in range(2):
        try:
            print(f"   [IA] Intento {intento + 1}/2")
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)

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

        except Exception as e:
            print(f"   [!] Error IA: {e}")
            await asyncio.sleep(2)

    return False


# ============================================================
# JSON
# ============================================================

def extraer_json(texto):
    if not texto: return None
    try: return json.loads(texto)
    except Exception: pass

    limpio = texto.replace("```json", "").replace("```", "").strip()
    try: return json.loads(limpio)
    except Exception: pass

    match = re.search(r"\{.*\}", texto, re.DOTALL)
    if match:
        try: return json.loads(match.group(0))
        except Exception: pass

    return None


# ============================================================
# VALIDAR GUION
# ============================================================

def validar_guion(datos):

    if not isinstance(datos, dict): return False
    personaje = datos.get("personaje")
    escenas = datos.get("escenas")

    if not personaje or not isinstance(escenas, list): return False
    if len(escenas) != 6:
        print(f"   [!] Se esperaban 6 escenas y llegaron {len(escenas)}.")
        return False

    personaje_norm = normalizar_texto(personaje)

    for i, escena in enumerate(escenas):
        if not isinstance(escena, dict): return False
        if not escena.get("texto") or not escena.get("busqueda_internet") or not escena.get("prompt_emergencia"): return False
        if not escena.get("tema_visual"):
            print(f"   [!] Falta tema_visual en escena {i + 1}")
            return False

        busqueda_norm = normalizar_texto(escena["busqueda_internet"])
        if personaje_norm not in busqueda_norm:
            print(f"   [!] Escena {i + 1} no menciona al personaje en la búsqueda.")
            return False

    apertura = normalizar_texto(escenas[0]["texto"])
    primeras_palabras = " ".join(apertura.split()[:10])

    if personaje_norm not in primeras_palabras:
        print("   [!] El personaje no aparece al principio.")
        return False

    return True


# ============================================================
# GENERAR GUION
# ============================================================

async def generar_guion(historial, personajes_usados):

    historial_limitado = historial[-25000:] if historial else "Ninguno."
    personajes = ", ".join(personajes_usados) if personajes_usados else "Ninguno."

    prompt = f"""
Crea un YouTube Short sobre UN SOLO héroe o villano de Marvel, DC o cómics.
PERSONAJES YA UTILIZADOS: {personajes}
NO repitas esos personajes.
HISTORIAL: {historial_limitado}

==========================================================
ESTRUCTURA
EXACTAMENTE 6 ESCENAS.
ESCENA 1: APERTURA.
ESCENAS 2, 3, 4, 5 y 6: 5 CURIOSIDADES.
==========================================================
APERTURA
El espectador debe saber inmediatamente de quién trata el vídeo.
El nombre del personaje debe aparecer en las primeras palabras.
==========================================================
CURIOSIDADES
Exactamente 5. Sorprendentes, concretas y relacionadas con el personaje.
==========================================================
IMÁGENES
Para cada escena, describe en "tema_visual" qué debería verse. Ej: "Wolverine fighting the Hulk in his first comic appearance". NO uses genéricos.
==========================================================
FORMATO JSON
Devuelve SOLO JSON estricto con las 6 escenas (la 1ra apertura, las 5 restantes curiosidades).
"""

    schema = {
        "type": "object",
        "properties": {
            "personaje": {"type": "string"},
            "titulo_youtube": {"type": "string"},
            "descripcion_youtube": {"type": "string"},
            "resumen_curiosidades": {"type": "string"},
            "escenas": {
                "type": "array",
                "minItems": 6,
                "maxItems": 6,
                "items": {
                    "type": "object",
                    "properties": {
                        "tipo": {"type": "string"},
                        "texto": {"type": "string"},
                        "tema_visual": {"type": "string"},
                        "busqueda_internet": {"type": "string"},
                        "prompt_emergencia": {"type": "string"}
                    },
                    "required": ["tipo", "texto", "tema_visual", "busqueda_internet", "prompt_emergencia"],
                    "additionalProperties": False
                }
            }
        },
        "required": ["personaje", "titulo_youtube", "descripcion_youtube", "resumen_curiosidades", "escenas"],
        "additionalProperties": False
    }

    for intento in range(8):
        try:
            print(f"\n🧠 GENERANDO GUION — INTENTO {intento + 1}/8")
            respuesta = client.chat.completions.create(
                model=MODELO_ELEGIDO,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.85,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "guion_friki", "strict": True, "schema": schema}
                }
            )

            datos = extraer_json(respuesta.choices[0].message.content)

            if not validar_guion(datos):
                print("   ❌ Guion inválido.")
                await asyncio.sleep(2)
                continue

            personaje_norm = normalizar_texto(datos["personaje"])
            repetido = any(normalizar_texto(usado) == personaje_norm for usado in personajes_usados)

            if repetido:
                print(f"   ❌ Personaje repetido: {datos['personaje']}")
                await asyncio.sleep(1)
                continue

            datos["escenas"][0]["tipo"] = "apertura"
            for i in range(1, 6):
                datos["escenas"][i]["tipo"] = "curiosidad"

            return datos

        except Exception as e:
            print(f"   ❌ Error Groq: {e}")
            await asyncio.sleep(4)

    return None


# ============================================================
# CREAR SUBTÍTULO
# ============================================================

def obtener_fuentes():
    return [
        "impact.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/arialbd.ttf"
    ]


def cargar_fuente(texto, max_width=660):
    canvas = Image.new("RGB", (720, 200))
    draw = ImageDraw.Draw(canvas)

    for tamaño in range(76, 40, -2):
        for ruta in obtener_fuentes():
            try:
                font = ImageFont.truetype(ruta, tamaño)
                bbox = draw.textbbox((0, 0), texto, font=font)
                if (bbox[2] - bbox[0]) <= max_width:
                    return font
            except Exception:
                continue

    return ImageFont.load_default()


def crear_subtitulo(texto, indice):
    img = Image.new("RGBA", (720, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    lineas = textwrap.wrap(texto, width=18) or [texto]
    font = cargar_fuente(max(lineas, key=len))

    alturas = []
    for linea in lineas:
        bbox = draw.textbbox((0, 0), linea, font=font, stroke_width=4)
        alturas.append(bbox[3] - bbox[1])

    alto_total = sum(alturas) + (len(lineas) - 1) * 12
    y = (400 - alto_total) // 2

    for linea in lineas:
        bbox = draw.textbbox((0, 0), linea, font=font, stroke_width=4)
        ancho = bbox[2] - bbox[0]
        x = (720 - ancho) / 2
        draw.text((x, y), linea, font=font, fill="#FFEA00", stroke_width=4, stroke_fill="black")
        y += (bbox[3] - bbox[1] + 12)

    ruta = f"cache/subtitulo_{indice}.png"
    img.save(ruta)
    return ruta


# ============================================================
# MAIN
# ============================================================

async def main():

    print("========================================")
    print("🚀 INICIANDO BOT FRIKI")
    print("========================================")

    # 1. Historial
    print("\n1. Revisando historial friki...")
    ruta_historial = "historial/historial_friki.txt"
    historial = cargar_historial()
    personajes_usados = extraer_personajes_historial(historial)
    print(f"   Historial cargado: {len(historial)} caracteres.")
    print("2. Personajes ya utilizados: " + str(personajes_usados[-15:]))

    # 2. Guion
    datos = await generar_guion(historial, personajes_usados)
    if not datos:
        print("❌ No se pudo generar un guion nuevo.")
        return

    personaje = datos["personaje"]
    titulo = datos["titulo_youtube"]
    descripcion = datos["descripcion_youtube"]
    escenas = datos["escenas"]

    print("\n✅ GUION LISTO")
    print(f"   Personaje: {personaje}")
    print(f"   Título: {titulo}")
    print(f"   Escenas: {len(escenas)}")
    print("\n   APERTURA:")
    print("   " + escenas[0]["texto"])

    clips = []
    hashes_usados = set()
    urls_usadas = set()

    # 3. Procesar Escenas
    for i, escena in enumerate(escenas):
        es_apertura = (i == 0)
        print("\n----------------------------------------")
        print(f"ESCENA {i + 1}/6")
        print("----------------------------------------")

        texto = escena["texto"]
        ruta_audio = f"cache/audio_{i}.mp3"
        ruta_imagen = f"cache/imagen_{i}.jpg"

        # Voz
        print("🎙️ Generando voz...")
        voz = edge_tts.Communicate(texto, "es-ES-AlvaroNeural", rate="+10%", pitch="+0Hz")
        await voz.save(ruta_audio)

        # Imagen
        encontrada = await buscar_imagen(personaje, escena, ruta_imagen, hashes_usados, urls_usadas, es_apertura)
        if not encontrada:
            print("\n   🧠 PLAN B: IMAGEN IA")
            encontrada = await generar_imagen_ia(personaje, escena, ruta_imagen, hashes_usados, es_apertura)

        if not encontrada:
            print(f"\n❌ No se consiguió imagen para escena {i + 1}. NO SE PUBLICARÁ.")
            return

        # Calcular Zoom y Audio
        audio = AudioFileClip(ruta_audio)
        duracion = audio.duration

        # Creación de imagen base con el Zoom lento (Efecto Ken Burns) creciendo un 5%
        velocidad_zoom = 0.05 / max(duracion, 1)
        clip_base = (
            ImageClip(ruta_imagen)
            .with_duration(duracion)
            .resized(lambda t: 1 + velocidad_zoom * t)
            .with_position(("center", "center"))
        )

        elementos = [clip_base]
        
        # Subtítulos con sincronización perfecta (por número de caracteres, no por número de palabras)
        palabras = texto.split()
        tamaño_chunk = 5 if es_apertura else 4
        chunks = [" ".join(palabras[j:j + tamaño_chunk]) for j in range(0, len(palabras), tamaño_chunk)]
        if not chunks: chunks = [texto]

        texto_sin_espacios = texto.replace(" ", "")
        total_caracteres = max(len(texto_sin_espacios), 1)

        tiempo_actual = 0
        for n, chunk in enumerate(chunks):
            chunk_sin_espacios = chunk.replace(" ", "")
            caracteres_chunk = len(chunk_sin_espacios)
            
            # Sincronización exacta midiendo letras
            duracion_chunk = duracion * (caracteres_chunk / total_caracteres)

            ruta_subtitulo = crear_subtitulo(chunk, f"{i}_{n}")
            subtitulo = (
                ImageClip(ruta_subtitulo)
                .with_duration(duracion_chunk)
                .with_start(tiempo_actual)
                .with_position(("center", 800))
            )

            elementos.append(subtitulo)
            tiempo_actual += duracion_chunk

        # Forzamos un tamaño máximo para recortar la imagen al crecer por el Zoom
        escena_video = (
            CompositeVideoClip(elementos, size=(720, 1280))
            .with_audio(audio)
        )
        clips.append(escena_video)

    if len(clips) != 6:
        print(f"❌ ERROR: se generaron {len(clips)} escenas.")
        return

    print("\n🎬 ENSAMBLANDO VÍDEO...")
    video = concatenate_videoclips(clips, method="compose")

    # 4. Música
    ruta_musica = obtener_musica_libre()
    if ruta_musica:
        try:
            musica = AudioFileClip(ruta_musica)
            if musica.duration >= video.duration:
                musica = musica.subclipped(0, video.duration)
            musica = musica.with_volume_scaled(0.035)
            if video.audio:
                video = video.with_audio(CompositeAudioClip([video.audio, musica]))
                print("   🎵 Música añadida a volumen bajo.")
        except Exception as e:
            print(f"   [!] Error música: {e}")
    else:
        print("   🔇 Vídeo sin música.")

    # 5. Render
    personaje_archivo = re.sub(r'[\\/*?:"<>|]', "", personaje).replace(" ", "_")
    ruta_final = f"video/Secretos_{personaje_archivo}_{random.randint(1000, 9999)}.mp4"

    print("\n🎬 RENDERIZANDO...")
    video.write_videofile(ruta_final, fps=30, codec="libx264", audio_codec="aac", preset="medium", threads=2)

    try: video.close()
    except Exception: pass

    for clip in clips:
        try: clip.close()
        except Exception: pass

    # 6. Youtube
    publicado = subir_a_youtube(ruta_final, titulo, descripcion)

    # 7. Guardar historial
    if publicado:
        with open(ruta_historial, "a", encoding="utf-8") as f:
            f.write(f"\n{personaje} - {titulo}\n")
        print("✅ Historial actualizado.")
    else:
        print("❌ No se actualiza el historial.")

    print("\n========================================")
    print("✅ BOT TERMINADO")
    print("========================================")


if __name__ == "__main__":
    asyncio.run(main())
