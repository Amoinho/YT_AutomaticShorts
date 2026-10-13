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
import numpy as np
from datetime import datetime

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
    CompositeAudioClip,
    VideoClip,
    concatenate_audioclips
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
rng = random.SystemRandom()


# ============================================================
# CARPETAS
# ============================================================

os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)
os.makedirs("musica_libre", exist_ok=True)
os.makedirs("sfx_libre", exist_ok=True)


# ============================================================
# LISTA DE PERSONAJES TIER S / FAMOSOS (75% PROBABILIDAD)
# ============================================================

PERSONAJES_FAMOSOS = [
    "Spider-Man", "Batman", "Deadpool", "Iron Man", "Wolverine", "Superman",
    "The Flash", "Joker", "Hulk", "Thor", "Loki", "Venom", "Capitán América",
    "Doctor Doom", "Wonder Woman", "Magneto", "Thanos", "Harley Quinn", "Nightwing",
    "Black Panther", "Daredevil", "Gamora", "Drax", "Sentry", "Punisher", "Aquaman",
    "Green Lantern", "Cyborg", "Doctor Strange", "Scarlet Witch", "Ghost Rider",
    "Miles Morales", "Spider-Gwen", "Red Hood", "Robin", "Batgirl", "Catwoman",
    "Lex Luthor", "Darkseid", "Bane", "Carnage", "Cyclops", "Storm", "Jean Grey",
    "Rogue", "Gambit", "Professor X", "Nightcrawler", "Colossus", "Star-Lord",
    "Groot", "Rocket Raccoon", "Nebula", "Ant-Man", "Winter Soldier", "Black Widow",
    "Hawkeye", "Vision", "Falcon", "Quicksilver", "Deathstroke", "Reverse-Flash",
    "Sinestro", "Brainiac", "Doomsday", "Shazam", "Black Adam", "Green Arrow",
    "Constantine", "Raven", "Starfire", "Beast Boy", "Blue Beetle", "Peacemaker",
    "Juggernaut", "Sabretooth", "Mystique", "Cable", "X-23", "Blade", "Captain Marvel",
    "Silver Surfer", "Galactus", "Green Goblin", "Doctor Octopus", "Kingpin",
    "Kraven the Hunter", "Mysterio", "Ultron", "Kang the Conqueror", "Two-Face",
    "Riddler", "Penguin", "Poison Ivy", "Scarecrow", "Supergirl", "Martian Manhunter",
    "Lobo", "Moon Knight", "Namor", "Zatanna", "Doctor Fate", "Red Skull"
]


# ============================================================
# TEXTO Y VOZ
# ============================================================

def normalizar_texto(texto):
    if not texto: return ""
    texto = str(texto).lower()
    reemplazos = {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u", "ü": "u", "ñ": "n"}
    for a, b in reemplazos.items():
        texto = texto.replace(a, b)
    texto = re.sub(r"[^a-z0-9\s]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()

def limpiar_texto(texto):
    if not texto: return ""
    return re.sub(r"\s+", " ", str(texto)).strip()

def limpiar_texto_para_voz(texto):
    texto_audio = str(texto)
    texto_audio = texto_audio.replace("*", "")
    
    texto_audio = re.sub(r'\d+[\uFE0F\u20E3]', '', texto_audio)
    texto_audio = re.sub(r'[^\w\s\.,!\?¿¡áéíóúÁÉÍÓÚñÑ\-]', '', texto_audio)
    texto_audio = re.sub(r'(?i)(curiosidad|número|numero|escena|punto)\s*\d+[\.:\-]*\s*', '', texto_audio)
    texto_audio = re.sub(r'^\s*\d+[\.\-\)]*\s*', '', texto_audio)
    
    diccionario_fonetico = {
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
        "Knull": "Nul", "Onslaught": "Ónslot"
    }
    
    for original, pronunciacion in diccionario_fonetico.items():
        texto_audio = re.sub(fr'(?i)\b{original}\b', pronunciacion, texto_audio)
        
    return texto_audio.strip()

def es_personaje_ambiguo(personaje):
    ambiguos = {
        "black adam", "flash", "the flash", "cyborg", "joker", "venom", 
        "the thing", "punisher", "daredevil", "kingpin", 
        "bane", "penguin", "riddler", "electro", "sandman", "lizard", 
        "vulture", "black widow", "vision", "falcon", "storm", "cyclops",
        "cable", "domino", "apocalypse", "magneto", "juggernaut", "mystique",
        "beast", "rogue", "gambit", "nightcrawler", "colossus", "kitty pryde",
        "shazam", "catwoman", "two-face", "poison ivy", "mr freeze", "lobo",
        "blade", "sentry", "robin", "raven", "knull", "gor"
    }
    return normalizar_texto(personaje) in ambiguos


# ============================================================
# HISTORIAL AVANZADO EN TXT (FORMATO DETALLADO POR ESCENAS)
# ============================================================

def cargar_historial():
    ruta = "historial/historial_friki.txt"
    personajes_usados = []
    historial_texto_completo = ""
    
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                historial_texto_completo = f.read()
                
            for linea in historial_texto_completo.splitlines():
                linea_str = linea.strip()
                if linea_str.startswith("PERSONAJE:"):
                    pers = linea_str.split("PERSONAJE:", 1)[1].strip()
                    if pers:
                        personajes_usados.append(pers)
                elif " | " in linea_str:
                    pers = linea_str.split(" | ")[0].strip()
                    if pers:
                        personajes_usados.append(pers)
                elif " - " in linea_str and not linea_str.startswith("---"):
                    pers = linea_str.split(" - ")[0].strip()
                    if pers:
                        personajes_usados.append(pers)
        except Exception:
            pass
        
    return personajes_usados, historial_texto_completo

def filtrar_historial_para_prompt(personaje, historial_completo):
    if not historial_completo:
        return "Sin historial previo registrado."
        
    bloques = historial_completo.split("----------------------------------------")
    bloques_personaje = []
    bloques_recientes = []
    
    if personaje:
        for b in bloques:
            if f"personaje: {personaje.lower()}" in b.lower() or f"{personaje.lower()} |" in b.lower():
                bloques_personaje.append(b.strip())
                
    for b in bloques[-4:]:
        if b.strip() and b.strip() not in bloques_personaje:
            bloques_recientes.append(b.strip())
            
    resultado = []
    if bloques_personaje:
        resultado.append(f"DATOS Y ESCENAS YA CONTADAS PREVIAMENTE SOBRE {personaje.upper()} (PROHIBIDO REPETIR ESTOS HECHOS):\n" + "\n\n".join(bloques_personaje))
        
    if bloques_recientes:
        resultado.append("ÚLTIMOS VÍDEOS DEL CANAL (NO REPETIR ESTAS MISMAS HISTORIAS):\n" + "\n\n".join(bloques_recientes[-2:]))
        
    texto_final = "\n\n".join(resultado)
    if len(texto_final) > 12000:
        texto_final = texto_final[-12000:]
        
    return texto_final or historial_completo[-6000:]

def guardar_historial(personaje, titulo, escenas, video_id="None"):
    ruta = "historial/historial_friki.txt"
    fecha_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    raw_id = f"{personaje}_{titulo}_{fecha_str}"
    id_guion = hashlib.sha256(raw_id.encode("utf-8")).hexdigest()
    
    lineas = [
        f"FECHA: {fecha_str}",
        f"ID_GUION: {id_guion}",
        f"VIDEO_ID: {video_id}",
        f"PERSONAJE: {personaje}",
        f"TITULO: {titulo}"
    ]
    
    for esc in escenas:
        texto_esc = esc.get("texto", "") if isinstance(esc, dict) else str(esc)
        texto_limpio = texto_esc.replace("*", "").strip()
        lineas.append(f"ESCENA: {texto_limpio}")
        
    lineas.append("----------------------------------------\n")
    
    with open(ruta, "a", encoding="utf-8") as f:
        f.write("\n".join(lineas))


# ============================================================
# MÚSICA Y SFX
# ============================================================

EXTENSIONES_AUDIO = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

def obtener_musica_libre():
    archivos = []
    if not os.path.exists("musica_libre"): return None
    for nombre in os.listdir("musica_libre"):
        ruta = os.path.join("musica_libre", nombre)
        if os.path.isfile(ruta) and os.path.splitext(nombre)[1].lower() in EXTENSIONES_AUDIO:
            archivos.append(ruta)
    if not archivos:
        print("   ℹ️ No hay música en 'musica_libre/'. El vídeo irá sin música de fondo.")
        return None
    rng.shuffle(archivos)
    print(f"   🎵 Música libre seleccionada: {os.path.basename(archivos[0])}")
    return archivos[0]

def obtener_sfx():
    archivos = []
    if not os.path.exists("sfx_libre"): return None
    for nombre in os.listdir("sfx_libre"):
        ruta = os.path.join("sfx_libre", nombre)
        if os.path.isfile(ruta) and os.path.splitext(nombre)[1].lower() in EXTENSIONES_AUDIO:
            archivos.append(ruta)
    if not archivos: return None
    rng.shuffle(archivos)
    return archivos[0]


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
        return False, "None"

    SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
    credentials = None

    if os.path.exists("token_youtube.pickle"):
        with open("token_youtube.pickle", "rb") as f:
            credentials = pickle.load(f)

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception as e:
                print(f"   [!] Error renovando el token: {e}")
                return False, "None"
        else:
            if not os.path.exists("client_secrets.json"): return False, "None"
            if os.getenv("GITHUB_ACTIONS"):
                print("   [!] ERROR: GitHub Actions no puede abrir el navegador.")
                return False, "None"
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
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
                    "title": titulo[:100],
                    "description": f"{descripcion}\n\n#Shorts #Marvel #DC #Comics #Superheroes #Curiosidades",
                    "categoryId": "24"
                },
                "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}
            },
            media_body=MediaFileUpload(ruta_video, chunksize=-1, resumable=True)
        )
        response = request.execute()
        video_id = response.get("id", "None")
        print("🎉 ¡PUBLICADO EN YOUTUBE!")
        print("https://youtube.com/shorts/" + video_id)
        return True, video_id
    except Exception as e:
        print(f"   [!] Error YouTube: {e}")
        return False, "None"


# ============================================================
# IMÁGENES
# ============================================================

def imagen_valida(ruta):
    try:
        with Image.open(ruta) as img:
            img.load()
            if img.width < 250 or img.height < 250 or img.width * img.height < 100000: return False
        return True
    except Exception: return False

def hash_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        img.thumbnail((64, 64))
        return hashlib.sha256(img.tobytes()).hexdigest()
    except Exception: return None

def calcular_bordes(img):
    try:
        gris = img.convert("L").resize((120, 120))
        datos = list(gris.filter(ImageFilter.FIND_EDGES).getdata())
        return sum(datos) / len(datos) if datos else 0
    except Exception: return 0

def porcentaje_negro(img):
    try:
        datos = list(img.resize((80, 80)).convert("RGB").getdata())
        if not datos: return 0
        negros = sum(1 for r, g, b in datos if (0.299 * r + 0.587 * g + 0.114 * b) < 22)
        return negros / len(datos)
    except Exception: return 0

def recorte_inteligente(img, objetivo_ancho=720, objetivo_alto=1280):
    ancho, alto = img.size
    ratio_objetivo = objetivo_ancho / objetivo_alto
    ratio_actual = ancho / alto

    if ratio_actual > 1.6:
        fondo = img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        fondo = fondo.filter(ImageFilter.GaussianBlur(radius=25))
        capa_oscura = Image.new("RGBA", fondo.size, (0, 0, 0, 150))
        fondo = fondo.convert("RGBA")
        fondo.alpha_composite(capa_oscura)
        fondo = fondo.convert("RGB")
        
        nuevo_h_orig = int(objetivo_ancho / ratio_actual)
        img_redim = img.resize((objetivo_ancho, nuevo_h_orig), Image.Resampling.LANCZOS)
        y_offset = (objetivo_alto - nuevo_h_orig) // 2
        fondo.paste(img_redim, (0, y_offset))
        return fondo

    if ratio_actual <= ratio_objetivo:
        nuevo_alto = int(ancho / ratio_objetivo)
        if nuevo_alto >= alto: return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
        posiciones = [0, int((alto - nuevo_alto)*0.15), int((alto - nuevo_alto)*0.30)]
        mejor, mejor_score = None, -999999
        for y in posiciones:
            recorte = img.crop((0, y, ancho, y + nuevo_alto))
            score = calcular_bordes(recorte) - (porcentaje_negro(recorte) * 60)
            if score > mejor_score: mejor_score, mejor = score, recorte
        if mejor is None: mejor = img.crop((0, 0, ancho, nuevo_alto))
        return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

    nuevo_ancho = int(alto * ratio_objetivo)
    if nuevo_ancho >= ancho: return img.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)
    
    margen = ancho - nuevo_ancho
    pasos = 10
    mejor, mejor_score = None, -999999
    
    for i in range(pasos + 1):
        x = int((margen / pasos) * i)
        recorte = img.crop((x, 0, x + nuevo_ancho, alto))
        mitad_y = alto // 2
        top_part = recorte.crop((0, 0, nuevo_ancho, mitad_y))
        bottom_part = recorte.crop((0, mitad_y, nuevo_ancho, alto))
        
        edges_top = calcular_bordes(top_part)
        edges_bottom = calcular_bordes(bottom_part)
        score_base = (edges_top * 2.0) + (edges_bottom * 0.5)
        score_base -= (porcentaje_negro(recorte) * 60)
        
        centro_recorte = x + (nuevo_ancho / 2)
        centro_original = ancho / 2
        distancia_normalizada = abs(centro_recorte - centro_original) / centro_original
        penalizacion_centro = (distancia_normalizada ** 2) * 0.4 
        
        score_final = score_base * (1.0 - penalizacion_centro)
        if (edges_top + edges_bottom) < 5: score_final -= 50
        
        if score_final > mejor_score:
            mejor_score = score_final
            mejor = recorte

    if mejor is None: mejor = img.crop((margen // 2, 0, margen // 2 + nuevo_ancho, alto))
    return mejor.resize((objetivo_ancho, objetivo_alto), Image.Resampling.LANCZOS)

def preparar_imagen(ruta):
    try:
        img = Image.open(ruta).convert("RGB")
        if img.width < 250 or img.height < 250: return False
        recorte_inteligente(img, 720, 1280).save(ruta, "JPEG", quality=95)
        return True
    except Exception: return False

def puntuacion_imagen(resultado, personaje, tema_visual, consulta, es_apertura=False):
    texto = normalizar_texto(" ".join(str(resultado.get(c, "")) for c in ["title", "url", "source", "image", "thumbnail"]))
    personaje_norm = normalizar_texto(personaje)
    score = 65 if personaje_norm in texto else 0

    buenos = ["official", "artwork", "illustration", "comic art", "comic", "poster", "promotional", "promo", "movie still", "film still", "scene", "concept art", "character art", "screencap"]
    for p in buenos:
        if p in texto: score += 7

    malas = ["phone", "smartphone", "screenshot", "screen shot", "comic store", "comic shop", "shelf", "shelves", "person holding", "holding comic", "bookstore", "store", "shopping", "advertisement", "advertising", "banner", "tracking", "restaurant", "hotel", "football", "soccer", "basketball", "hockey", "calendar", "schedule", "weather"]
    for p in malas:
        if p in texto: score -= 30

    return score

def crear_consultas_busqueda(personaje, tema_visual, busqueda, es_apertura):
    p = limpiar_texto(personaje)
    if es_personaje_ambiguo(p): p = f"{p} comic superhero"
    
    if es_apertura:
        return [f'"{p}" official character portrait', f'"{p}" official character art', f'"{p}" full body character', f'"{p}" comic character art', f'"{p}" movie still character', f'"{p}" promotional image']
    else:
        t = limpiar_texto(tema_visual)
        b = limpiar_texto(busqueda)
        consultas = []
        if t: consultas.extend([f'"{p}" "{t}"', f'"{p}" {t} artwork', f'"{p}" {t} comic', f'"{p}" {t} movie still'])
        if b: consultas.extend([f'"{p}" {b}', f'"{p}" {b} artwork', f'"{p}" {b} comic'])
        consultas.append(f'"{p}" character artwork')
        
        resultado, vistas = [], set()
        for c in consultas:
            clave = normalizar_texto(c)
            if clave and clave not in vistas:
                vistas.add(clave)
                resultado.append(c)
        return resultado

async def buscar_imagen_dinamica(personaje, tema_visual, busqueda, ruta_destino, hashes_usados, urls_usadas, es_apertura=False):
    consultas = crear_consultas_busqueda(personaje, tema_visual, busqueda, es_apertura)
    print(f"\n   🔎 BUSCANDO IMAGEN: {tema_visual[:40]}...")

    candidatos = []
    for consulta in consultas:
        try:
            await asyncio.sleep(0.65)
            buscador = DDGS()
            try: resultados = list(buscador.images(consulta, region="us-en", safesearch="off", max_results=20, backend="bing"))
            except TypeError: resultados = list(buscador.images(consulta, max_results=20))
            
            for resultado in resultados:
                url = resultado.get("image")
                if url and url not in urls_usadas:
                    candidatos.append((puntuacion_imagen(resultado, personaje, tema_visual, consulta, es_apertura), resultado, consulta))
        except Exception: pass

    candidatos.sort(key=lambda item: item[0], reverse=True)
    minimo_score = 45 if es_apertura else 15
    probados = 0

    for score, resultado, consulta in candidatos:
        if probados >= 40: break
        if score < minimo_score: continue
        probados += 1
        url = resultado.get("image")
        if not url: continue

        try:
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12, allow_redirects=True)
            if respuesta.status_code != 200 or len(respuesta.content) < 7000: continue
            with open(ruta_destino, "wb") as f: f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino): continue

            hash_actual = hash_imagen(ruta_destino)
            if not hash_actual or hash_actual in hashes_usados: continue

            hashes_usados.add(hash_actual)
            urls_usadas.add(url)
            print("   ✅ IMAGEN ACEPTADA")
            return True
        except Exception: continue

    return False

async def generar_imagen_ia_dinamica(personaje, tema_visual, prompt_emergencia, ruta_destino, hashes_usados, es_apertura=False):
    t = limpiar_texto(tema_visual)
    p = limpiar_texto(prompt_emergencia)
    
    if es_apertura: prompt_final = f"Vertical 9:16 professional character artwork of {personaje}. {t}. {p}. The main subject is clearly {personaje}. Professional Marvel or DC style promotional artwork."
    else: prompt_final = f"Vertical 9:16 professional superhero artwork. The main character is {personaje}. Visual subject: {t}. {p}. Professional comic or cinematic concept artwork."

    prompt_seguro = f"A comic book panel of {personaje}, marvel dc style, high quality"

    for intento in range(3):
        try:
            prompt_actual = prompt_final if intento < 2 else prompt_seguro
            print(f"   [IA] Intento {intento + 1}/3")
            url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt_actual) + "?width=720&height=1280&nologo=true&model=flux"
            
            respuesta = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
            if respuesta.status_code != 200 or len(respuesta.content) < 10000: continue
            with open(ruta_destino, "wb") as f: f.write(respuesta.content)
            if not imagen_valida(ruta_destino) or not preparar_imagen(ruta_destino): continue

            hash_actual = hash_imagen(ruta_destino)
            if hash_actual and hash_actual not in hashes_usados:
                hashes_usados.add(hash_actual)
                print("   ✅ Imagen IA aceptada.")
                return True
        except Exception: await asyncio.sleep(2)
    return False

def generar_imagen_emergencia(personaje, ruta_destino):
    try:
        img = Image.new("RGB", (720, 1280), color=(20, 24, 30))
        draw = ImageDraw.Draw(img)
        try: font = ImageFont.truetype("impact.ttf", 80)
        except: font = ImageFont.load_default()
        
        texto = f"ARCHIVOS\nSECRETOS:\n{personaje.upper()}"
        lineas = texto.split('\n')
        y = 500
        for linea in lineas:
            bbox = draw.textbbox((0, 0), linea, font=font)
            w = bbox[2] - bbox[0]
            draw.text(((720 - w) / 2, y), linea, font=font, fill=(80, 90, 100))
            y += 100
        img.save(ruta_destino, "JPEG", quality=90)
        return True
    except Exception:
        Image.new("RGB", (720, 1280), color=(0,0,0)).save(ruta_destino, "JPEG")
        return True


# ============================================================
# SELECCIÓN 100% ALEATORIA (75% / 25%) Y GENERACIÓN DE GUIONES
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

def validar_guion(datos):
    if not isinstance(datos, dict): return False
    if not datos.get("personaje") or not isinstance(datos.get("escenas"), list) or len(datos["escenas"]) != 6: return False
    for escena in datos["escenas"]:
        for key in ["texto", "tema_visual_1", "busqueda_internet_1", "prompt_emergencia_1", "tema_visual_2", "busqueda_internet_2", "prompt_emergencia_2"]:
            if not escena.get(key): return False
    return True

def decidir_personaje():
    """
    75% de probabilidad: Elige de forma 100% aleatoria de toda la lista de Famosos TIER S (sin penalizar repetidos).
    25% de probabilidad: Devuelve None para que la IA elija libremente un personaje de culto / nicho.
    """
    tirada = rng.randint(1, 100)
    
    if tirada <= 75:
        disponibles = PERSONAJES_FAMOSOS[:]
        rng.shuffle(disponibles)
        elegido = rng.choice(disponibles)
        return elegido, True
    else:
        return None, False

async def generar_guion(historial_completo):
    personaje_fijado, es_famoso = decidir_personaje()
    historial_filtrado = filtrar_historial_para_prompt(personaje_fijado, historial_completo)

    formatos_disponibles = [
        {
            "nombre": "CURIOSIDADES SOBRE EL PERSONAJE",
            "enfoque": "Narra curiosidades y datos reales de los cómics del personaje (cosas curiosas que no todos saben pero son curiosidades de comics o guiños a las peliculas o guiños en otras series y cosas de este estilo)."
        },
        {
            "nombre": "HISTORIA OSCURA O PERTURBADORA DE UN CÓMIC",
            "enfoque": "Cuenta una historia aterradora, prohibida o traumatizante que ocurrió en un cómic oficial. Narra el detonante, la escalada del horror, la acción extrema y la dura secuela final."
        },
        {
            "nombre": "ENFRENTAMIENTO SALVAJE O HUMILLACIÓN HISTÓRICA",
            "enfoque": "Relata un combate brutal entre dos personajes donde uno humilló por completo al otro o usó un truco inesperado y despiadado para ganar."
        },
        {
            "nombre": "LA VERSIÓN ALTERNATIVA MÁS ROTA Y PELIGROSA",
            "enfoque": "Describe una versión multiversal, mutación o posesión donde el personaje rompió todos los límites morales y de poder. Explica qué causó el cambio y qué locuras cometió."
        },
        {
            "nombre": "CURIOSIDADES OCULTAS Y SECRETOS NUNCA CONTADOS",
            "enfoque": "Narra curiosidades y datos reales de los cómics que el 99% desconoce (orígenes insólitos de poderes, trajes prohibidos, censuras editoriales históricas)."
        },
        {
            "nombre": "EL MOMENTO MÁS TRÁGICO O DESGARRADOR",
            "enfoque": "Cuenta el día en que el personaje sufrió su mayor pérdida o se vio obligado a cometer un sacrificio imperdonable que lo cambió para siempre."
        },
        {
            "nombre": "MOMENTO ABSURDO O BIZARRO QUE ES 100% CANON",
            "enfoque": "Cuenta una situación ridícula, bizarra o surrealista que parece mentira o parodia pero que ocurrió de verdad en los cómics oficiales."
        },
        {
            "nombre": "TRAICIÓN HISTÓRICA ENTRE ALIADOS",
            "enfoque": "Relata una puñalada por la espalda devastadora entre personajes que eran íntimos amigos o miembros del mismo equipo de superhéroes."
        }
    ]
    formato = rng.choice(formatos_disponibles)

    if es_famoso:
        instruccion_personaje = f"""
REGLA OBLIGATORIA DE PROTAGONISTA:
- El vídeo DEBE ser 100% sobre: {personaje_fijado}.
- El campo "personaje" en tu JSON debe ser exactamente "{personaje_fijado}".
"""
    else:
        instruccion_personaje = """
REGLA OBLIGATORIA DE PROTAGONISTA (CATEGORÍA ESPECIAL DE CULTO / NICHO):
- Debes elegir OBLIGATORIAMENTE a un personaje de Marvel o DC que sea MENOS CONOCIDO, de culto, secundario, cósmico oscuro, antihéroe o villano de nicho.
- ESTÁ TOTALMENTE PROHIBIDO elegir a personajes populares de primera línea (como Spider-Man, Batman, Superman, Iron Man, Wolverine, Joker, Hulk, Thor, etc.).
- ¡NO TE DAMOS EJEMPLOS para no condicionarte! Explora libremente el catálogo profundo de los cómics y elige a un personaje fascinante que merezca ser descubierto.
- Pon el nombre del personaje elegido en el campo "personaje" del JSON.
"""

    prompt = f"""
ERES UN GUIONISTA HUMANO Y CREADOR DE CONTENIDO VIRAL DE YOUTUBE SHORTS / TIKTOK EXPERTO EN CÓMICS (MARVEL Y DC).
Tus vídeos destacan porque hablas con total naturalidad, vas directo al grano, explicas el contexto de forma transparente para que cualquiera lo entienda y enganchas desde la primera frase.

{instruccion_personaje}

FORMATO DEL VÍDEO: {formato["nombre"]}
OBJETIVO NARRATIVO: {formato["enfoque"]}

HISTORIAL PREVIO (PROHIBIDO REPETIR CUALQUIERA DE ESTOS HECHOS O ESCENAS):
{historial_filtrado}

REGLAS DE ORO DE REDACCIÓN Y RETENCIÓN:
1. NATURALIDAD HUMANA: Escribe como hablaría un colega apasionado contando un chisme épico o datos súper curiosos. PROHIBIDO sonar a Wikipedia o IA. Prohibido usar clichés robóticos como "cabe mencionar", "fascinante", "icónico", "sin lugar a dudas", "en el vasto universo" o "demostrando su poder".
2. CLARIDAD Y CONTEXTO: Explica bien el QUÉ, el POR QUÉ y el CÓMO. Que nadie se pierda con nombres de tierras o sagas complejas sin antes entender lo que está pasando.
3. ESTRUCTURA ESCENA POR ESCENA (6 ESCENAS):
   - Escena 1 (Gancho letal, 12-18 palabras): Empieza soltando el misterio, curiosidad o bomba del vídeo.
   - Escenas 2, 3, 4 y 5 (Desarrollo dinámico, 16-24 palabras cada una): Conectores fluidos y naturales ("Además...", "Lo más curioso es que...", "Pero en otra ocasión...", "Incluso hubo un guiño cuando...").
   - Escena 6 (Remate y llamada a comentarios): Dato o desenlace final impactante + una pregunta directa al espectador para generar debate en los comentarios.
4. SUBTÍTULOS RESALTADOS EN AMARILLO: Encierra entre asteriscos (*PALABRA*) entre 1 y 2 palabras clave de alto impacto por escena (Ejemplo: "Su traje *ORIGINAL* tenía alas.").
5. PROHIBIDO usar emojis de números (1️⃣, 2️⃣) o viñetas ("Punto 1:", "Dato 2:").

DOBLE IMAGEN POR ESCENA (EN INGLÉS):
Rellena para cada escena 2 imágenes:
- tema_visual_1 y tema_visual_2: Descripción visual clara en inglés.
- busqueda_internet_1 y busqueda_internet_2: Término de búsqueda en inglés para Bing Images.
- prompt_emergencia_1 y prompt_emergencia_2: Prompt estilo cómic detallado en inglés para IA por si falla la búsqueda.
"""
    schema = {
        "type": "object",
        "properties": {
            "personaje": {"type": "string"},
            "titulo_youtube": {"type": "string"},
            "descripcion_youtube": {"type": "string"},
            "resumen_curiosidades": {"type": "string", "description": "Breve frase resumiendo el hecho para no repetirlo jamás"},
            "escenas": {
                "type": "array",
                "minItems": 6,
                "maxItems": 6,
                "items": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "tema_visual_1": {"type": "string"},
                        "busqueda_internet_1": {"type": "string"},
                        "prompt_emergencia_1": {"type": "string"},
                        "tema_visual_2": {"type": "string"},
                        "busqueda_internet_2": {"type": "string"},
                        "prompt_emergencia_2": {"type": "string"}
                    },
                    "required": ["texto", "tema_visual_1", "busqueda_internet_1", "prompt_emergencia_1", "tema_visual_2", "busqueda_internet_2", "prompt_emergencia_2"],
                    "additionalProperties": False
                }
            }
        },
        "required": ["personaje", "titulo_youtube", "descripcion_youtube", "resumen_curiosidades", "escenas"],
        "additionalProperties": False
    }

    for intento in range(6):
        try:
            pers_debug = personaje_fijado if es_famoso else "Nicho Libre"
            print(f"\n🧠 GENERANDO GUION [{pers_debug} | {formato['nombre'][:25]}...] — INTENTO {intento + 1}/6")
            respuesta = client.chat.completions.create(
                model=MODELO_ELEGIDO,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                response_format={"type": "json_schema", "json_schema": {"name": "guion_avanzado", "strict": True, "schema": schema}}
            )
            datos = extraer_json(respuesta.choices[0].message.content)
            if validar_guion(datos):
                if es_famoso:
                    datos["personaje"] = personaje_fijado
                return datos
            await asyncio.sleep(2)
        except Exception as e:
            print(f"   [!] Error en llamada de guion: {e}")
            await asyncio.sleep(4)
    return None


# ============================================================
# SUBTÍTULOS DINÁMICOS DE 1 O 2 PALABRAS (TAMAÑO AJUSTADO AL MARCO)
# ============================================================

def dividir_en_chunks_dinamicos(texto):
    palabras = texto.split()
    if not palabras:
        return [texto]

    conectores_cortos = {
        "el", "la", "los", "las", "un", "una", "unos", "unas",
        "de", "del", "al", "a", "en", "con", "por", "para", "sin",
        "su", "sus", "mi", "tu", "se", "le", "les", "lo", "me", "te", "nos",
        "no", "ni", "sí", "si", "que", "qué", "y", "e", "o", "u",
        "pero", "como", "más", "muy", "tan", "ya", "fue", "era", "son", "es"
    }

    chunks = []
    i = 0
    n = len(palabras)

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

def obtener_fuentes():
    return [
        "impact.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/arialbd.ttf"
    ]

def cargar_fuente(texto, max_width=570, es_apertura=False):
    """
    Ajusta el tamaño de fuente un pelín más pequeño y mide el texto en MAYÚSCULAS
    con su borde (stroke_width=6) dentro de un margen seguro de 570px para que jamás
    se salga del marco de 720px ni siquiera durante el efecto pop-in.
    """
    canvas = Image.new("RGB", (720, 200))
    draw = ImageDraw.Draw(canvas)
    max_size = 90 if es_apertura else 78
    min_size = 36

    texto_mayus = texto.upper()
    palabras_sueltas = texto_mayus.split() or [texto_mayus]

    for tamaño in range(max_size, min_size, -2):
        for ruta in obtener_fuentes():
            try:
                font = ImageFont.truetype(ruta, tamaño)
                # Comprobamos que tanto la línea entera como cualquier palabra larga quepan en 570px
                bbox_total = draw.textbbox((0, 0), texto_mayus, font=font, stroke_width=6)
                ancho_total = bbox_total[2] - bbox_total[0]
                
                cabe_palabra_mas_larga = True
                for p in palabras_sueltas:
                    bbox_p = draw.textbbox((0, 0), p, font=font, stroke_width=6)
                    if (bbox_p[2] - bbox_p[0]) > max_width:
                        cabe_palabra_mas_larga = False
                        break

                if ancho_total <= max_width and cabe_palabra_mas_larga:
                    return font
            except Exception:
                continue
    return ImageFont.load_default()

def crear_subtitulo_rich_text(texto_crudo, indice, es_apertura=False):
    texto_limpio = texto_crudo.replace("*", "").upper()
    max_ancho_seguro = 570
    
    font = cargar_fuente(texto_limpio, max_width=max_ancho_seguro, es_apertura=es_apertura)

    tokens = []
    for word in texto_crudo.split():
        if "*" in word:
            tokens.append({"text": word.replace("*", "").upper(), "color": "#FFEA00"})
        else:
            tokens.append({"text": word.upper(), "color": "#FFFFFF"})

    img = Image.new("RGBA", (720, 350), (0, 0, 0, 0))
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
            current_line = [t]
            current_w = w + space_width
    if current_line:
        lines.append(current_line)

    alturas = []
    for line in lines:
        bbox = draw.textbbox((0, 0), " ".join([t["text"] for t in line]), font=font, stroke_width=6)
        alturas.append(bbox[3] - bbox[1])
        
    y = (350 - (sum(alturas) + (len(lines) - 1) * 14)) // 2

    for i, line in enumerate(lines):
        line_w = draw.textlength(" ".join([t["text"] for t in line]), font=font)
        x = (720 - line_w) / 2
        for t in line:
            draw.text((x, y), t["text"], font=font, fill=t["color"], stroke_width=6, stroke_fill="black")
            x += draw.textlength(t["text"], font=font) + space_width
        y += alturas[i] + 14

    ruta = f"cache/subtitulo_{indice}.png"
    img.save(ruta)
    return ruta

class PopInSubtitleClip(VideoClip):
    def __init__(self, img_path, dur):
        super().__init__()
        self.img_pil = Image.open(img_path).convert("RGBA")
        self.duration = dur
        self.end = dur
        self.size = (720, 350)
        self.has_constant_size = False
        
        def make_color_frame(t):
            scale = 1.12 - (t / 0.12) * 0.12 if t < 0.12 else 1.0
            new_w, new_h = int(720 * scale), int(350 * scale)
            res = self.img_pil.resize((new_w, new_h), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (720, 350), (0,0,0))
            canvas.paste(res.convert("RGB"), ((720-new_w)//2, (350-new_h)//2))
            return np.array(canvas)

        def make_mask_frame(t):
            scale = 1.12 - (t / 0.12) * 0.12 if t < 0.12 else 1.0
            new_w, new_h = int(720 * scale), int(350 * scale)
            res = self.img_pil.resize((new_w, new_h), Image.Resampling.LANCZOS)
            canvas = Image.new("L", (720, 350), 0)
            canvas.paste(res.split()[3], ((720-new_w)//2, (350-new_h)//2))
            return np.array(canvas) / 255.0

        self.make_frame = make_color_frame
        self.frame_function = make_color_frame
        
        mask_clip = VideoClip(is_mask=True)
        mask_clip.make_frame = make_mask_frame
        mask_clip.frame_function = make_mask_frame
        mask_clip.duration = dur
        mask_clip.end = dur
        self.mask = mask_clip


# ============================================================
# COMPOSICIÓN VISUAL (CÁMARA DINÁMICA Y TRANSICIONES)
# ============================================================

def aplicar_transicion(clip, dur_transicion=0.35):
    tipo = rng.choice(["slide_left", "slide_right", "slide_bottom"])
    if tipo == "slide_left": return clip.with_position(lambda t: (int(720 * (1 - t/dur_transicion)), 0) if t < dur_transicion else (0, 0))
    elif tipo == "slide_right": return clip.with_position(lambda t: (int(-720 * (1 - t/dur_transicion)), 0) if t < dur_transicion else (0, 0))
    elif tipo == "slide_bottom": return clip.with_position(lambda t: (0, int(1280 * (1 - t/dur_transicion))) if t < dur_transicion else (0, 0))
    return clip

def crear_clip_visual(ruta_imagen, duracion, aplicar_trans):
    img_pil = Image.open(ruta_imagen).convert("RGB")
    img_pil = img_pil.resize((720, 1280), Image.Resampling.LANCZOS)
    
    tipo_movimiento = rng.choice(['zoom_in', 'zoom_out', 'pan_left', 'pan_right', 'pan_up', 'pan_down', 'zoom_in_left', 'zoom_in_right'])
    intensidad = rng.uniform(0.15, 0.25) 
    
    def frame_func(t):
        progreso = min(t / max(duracion, 0.1), 1.0)
        zoom, x_offset_pct, y_offset_pct = 1.0, 0.5, 0.5
        
        if tipo_movimiento == 'zoom_in': zoom = 1.0 + (intensidad * progreso)
        elif tipo_movimiento == 'zoom_out': zoom = (1.0 + intensidad) - (intensidad * progreso)
        elif tipo_movimiento == 'pan_left': zoom = 1.0 + intensidad; x_offset_pct = 1.0 - progreso
        elif tipo_movimiento == 'pan_right': zoom = 1.0 + intensidad; x_offset_pct = progreso
        elif tipo_movimiento == 'pan_up': zoom = 1.0 + intensidad; y_offset_pct = 1.0 - progreso
        elif tipo_movimiento == 'pan_down': zoom = 1.0 + intensidad; y_offset_pct = progreso
        elif tipo_movimiento == 'zoom_in_left': zoom = 1.0 + (intensidad * progreso); x_offset_pct = 0.2
        elif tipo_movimiento == 'zoom_in_right': zoom = 1.0 + (intensidad * progreso); x_offset_pct = 0.8

        new_w, new_h = 720 / zoom, 1280 / zoom
        x0, y0 = (720 - new_w) * x_offset_pct, (1280 - new_h) * y_offset_pct
        
        frame = img_pil.transform((720, 1280), Image.Transform.EXTENT, data=(x0, y0, x0 + new_w, y0 + new_h), resample=Image.Resampling.BICUBIC)
        return np.array(frame)

    class KenBurnsClip(VideoClip):
        def __init__(self, f_func, dur):
            super().__init__()
            self.make_frame = f_func
            self.frame_function = f_func
            self.duration = dur
            self.end = dur
            self.size = (720, 1280)
            self.has_constant_size = True

    clip = KenBurnsClip(frame_func, duracion)
    
    if aplicar_trans:
        clip = aplicar_transicion(clip)
        clip = CompositeVideoClip([clip], size=(720, 1280)).with_duration(duracion)
        
    return clip


# ============================================================
# MAIN
# ============================================================

async def main():
    print("========================================")
    print("🚀 INICIANDO BOT FRIKI (VERSIÓN FINAL OPTIMIZADA)")
    print("========================================")

    personajes_usados, historial_completo = cargar_historial()
    print(f"\n1. Historial TXT cargado: {len(personajes_usados)} vídeos registrados en total.")
    
    datos = await generar_guion(historial_completo)
    if not datos:
        print("❌ No se pudo generar un guion válido.")
        return

    personaje, titulo, descripcion = datos["personaje"], datos["titulo_youtube"], datos["descripcion_youtube"]
    escenas = datos["escenas"]
    
    print("\n✅ GUION LISTO")
    print(f"   Personaje: {personaje}\n   Título: {titulo}")

    clips, hashes_usados, urls_usadas = [], set(), set()

    for i, escena in enumerate(escenas):
        es_apertura = (i == 0)
        print(f"\n--- ESCENA {i + 1}/6 ---")
        
        # VOZ EDGE-TTS CON ÁLVARO Y REINTENTOS
        texto = escena["texto"]
        ruta_audio = f"cache/audio_{i}.mp3"
        print("🎙️ Generando voz...")
        texto_limpio_audio = limpiar_texto_para_voz(texto)
        
        for intento_voz in range(4):
            try:
                await edge_tts.Communicate(
                    texto_limpio_audio,
                    "es-ES-AlvaroNeural",
                    rate="+16%",
                    pitch="+0Hz",
                    volume="+25%"
                ).save(ruta_audio)
                break
            except Exception as e:
                if intento_voz == 3:
                    raise e
                await asyncio.sleep(2 * (intento_voz + 1))
        
        audio_voz = AudioFileClip(ruta_audio)
        
        try:
            audio_voz = audio_voz.with_volume_scaled(1.5)
        except AttributeError:
            audio_voz = audio_voz.volumex(1.5)
            
        duracion_total = audio_voz.duration
        dur_mitad = duracion_total / 2.0

        # BUSCAR LAS 2 IMÁGENES DE LA ESCENA
        rutas_imgs_escena = []
        for j in [1, 2]:
            t_visual = escena[f"tema_visual_{j}"]
            busqueda = escena[f"busqueda_internet_{j}"]
            p_emerg = escena[f"prompt_emergencia_{j}"]
            r_img = f"cache/imagen_{i}_{j}.jpg"
            
            encontrada = await buscar_imagen_dinamica(personaje, t_visual, busqueda, r_img, hashes_usados, urls_usadas, es_apertura)
            if not encontrada: encontrada = await generar_imagen_ia_dinamica(personaje, t_visual, p_emerg, r_img, hashes_usados, es_apertura)
            if not encontrada: generar_imagen_emergencia(personaje, r_img)
            rutas_imgs_escena.append(r_img)

        # ENSAMBLAR CLIPS VISUALES Y TRANSICIONES
        trans_1 = True if i > 0 else False 
        trans_2 = False 
        
        clip_v1 = crear_clip_visual(rutas_imgs_escena[0], dur_mitad, aplicar_trans=trans_1)
        clip_v2 = crear_clip_visual(rutas_imgs_escena[1], dur_mitad, aplicar_trans=trans_2).with_start(dur_mitad)
        
        elementos = [clip_v1, clip_v2]

        # SFX EXCLUSIVO PARA LA PRIMERA ESCENA (i == 0)
        audios_escena = [audio_voz]
        
        if i == 0:
            ruta_sfx = obtener_sfx()
            if ruta_sfx:
                try: 
                    sfx_clip = AudioFileClip(ruta_sfx).with_volume_scaled(0.6)
                    if sfx_clip.duration > duracion_total:
                        sfx_clip = sfx_clip.subclipped(0, duracion_total)
                    audios_escena.append(sfx_clip)
                    print("   🔊 SFX inicial de impacto añadido.")
                except Exception: pass

        audio_final_escena = CompositeAudioClip(audios_escena)

        # SUBTÍTULOS DINÁMICOS DE 1 O 2 PALABRAS
        chunks = dividir_en_chunks_dinamicos(texto)

        pesos_chunks = [max(len(c.replace("*", "").replace(" ", "")), 2) for c in chunks]
        total_pesos = max(sum(pesos_chunks), 1)

        pos_y = 380 if es_apertura else 730
        tiempo_actual = 0
        
        for n, chunk in enumerate(chunks):
            duracion_chunk = duracion_total * (pesos_chunks[n] / total_pesos)
            ruta_subtitulo = crear_subtitulo_rich_text(chunk, f"{i}_{n}", es_apertura)
            sub_clip = PopInSubtitleClip(ruta_subtitulo, duracion_chunk).with_start(tiempo_actual).with_position(("center", pos_y))
            elementos.append(sub_clip)
            tiempo_actual += duracion_chunk

        clips.append(CompositeVideoClip(elementos, size=(720, 1280)).with_audio(audio_final_escena))

    if len(clips) != 6: return

    print("\n🎬 ENSAMBLANDO VÍDEO...")
    video = concatenate_videoclips(clips, method="compose")

    # ============================================================
    # MÚSICA DE FONDO
    # ============================================================
    ruta_musica = obtener_musica_libre()
    if ruta_musica:
        try:
            musica = AudioFileClip(ruta_musica)
            
            if musica.duration > 45:
                inicio_musica = rng.uniform(15, 35)
                musica = musica.subclipped(inicio_musica, musica.duration)
            
            if musica.duration < video.duration:
                num_loops = int(video.duration // musica.duration) + 1
                musica = concatenate_audioclips([musica] * num_loops)

            musica = musica.subclipped(0, video.duration)
            
            try:
                musica = musica.with_volume_scaled(0.15)
            except AttributeError:
                musica = musica.volumex(0.15)
            
            if video.audio: 
                video = video.with_audio(CompositeAudioClip([video.audio, musica]))
            else:
                video = video.with_audio(musica)
                
            print("   ✅ Música de fondo aplicada (Intro saltada, Vol 15%).")
        except Exception as e:
            print(f"   [!] Error aplicando la música: {e}")

    personaje_archivo = re.sub(r'[\\/*?:"<>|]', "", personaje).replace(" ", "_")
    ruta_final = f"video/Secretos_{personaje_archivo}_{rng.randint(1000, 9999)}.mp4"

    print("\n🎬 RENDERIZANDO...")
    video.write_videofile(ruta_final, fps=30, codec="libx264", audio_codec="aac", preset="medium", threads=2)

    try: video.close()
    except Exception: pass

    publicado, video_id = subir_a_youtube(ruta_final, titulo, descripcion)
    if publicado:
        guardar_historial(personaje, titulo, escenas, video_id=video_id)
        print("✅ Historial TXT actualizado con la nueva estructura detallada por escenas.")
    else:
        guardar_historial(personaje, titulo, escenas, video_id="Prueba_Local")
        print("ℹ️ Vídeo generado localmente y registrado en el historial TXT.")

if __name__ == "__main__":
    asyncio.run(main())