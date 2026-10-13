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
        "Doomsday": "Dúmsdei", "Darkseid": "Dárksaid"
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
        "blade", "sentry", "robin", "raven"
    }
    return normalizar_texto(personaje) in ambiguos


# ============================================================
# HISTORIAL AVANZADO EN TXT
# ============================================================

def cargar_historial():
    ruta = "historial/historial_friki.txt"
    personajes_usados = []
    historial_texto = ""
    
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                historial_texto = f.read()
                
            for linea in historial_texto.splitlines():
                if " | " in linea:
                    pers = linea.split(" | ")[0].strip()
                    if pers:
                        personajes_usados.append(pers)
                elif " - " in linea:
                    pers = linea.split(" - ")[0].strip()
                    if pers:
                        personajes_usados.append(pers)
        except Exception:
            pass
        
    historial_limitado = historial_texto[-12000:] if len(historial_texto) > 12000 else historial_texto
    return personajes_usados, historial_limitado

def guardar_historial(personaje, titulo, resumen):
    ruta = "historial/historial_friki.txt"
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(f"{personaje} | {titulo} | {resumen}\n")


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
        return False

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
                return False
        else:
            if not os.path.exists("client_secrets.json"): return False
            if os.getenv("GITHUB_ACTIONS"):
                print("   [!] ERROR: GitHub Actions no puede abrir el navegador.")
                return False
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
# SELECCIÓN ALEATORIA REAL Y PROMPT VIRAL DE ALTA RETENCIÓN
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

def elegir_personaje_aleatorio(personajes_usados):
    todos_los_personajes = [
        # Marvel & DC Principales y Secundarios de Culto (Todos con el mismo peso aleatorio)
        "Spider-Man", "Batman", "Deadpool", "Iron Man", "Wolverine", "Superman",
        "The Flash", "Joker", "Hulk", "Thor", "Loki", "Venom", "Captain America",
        "Doctor Doom", "Wonder Woman", "Magneto", "Thanos", "Harley Quinn", "Nightwing",
        "Black Panther", "Daredevil", "Sentry", "Punisher", "Aquaman",
        "Green Lantern", "Cyborg", "Doctor Strange", "Scarlet Witch", "Ghost Rider",
        "Miles Morales", "Spider-Gwen", "Red Hood", "Robin", "Batgirl", "Catwoman",
        "Lex Luthor", "Darkseid", "Bane", "Carnage", "Cyclops", "Storm", "Jean Grey",
        "Rogue", "Gambit", "Professor X", "Nightcrawler", "Colossus", "Star-Lord",
        "Groot", "Rocket Raccoon", "Ant-Man", "Winter Soldier", "Black Widow",
        "Hawkeye", "Vision", "Quicksilver", "Deathstroke", "Reverse-Flash",
        "Sinestro", "Brainiac", "Doomsday", "Shazam", "Black Adam", "Green Arrow",
        "Constantine", "Raven", "Starfire", "Beast Boy", "Blue Beetle", "Peacemaker",
        "Juggernaut", "Sabretooth", "Mystique", "Cable", "X-23", "Blade", "Captain Marvel",
        "Silver Surfer", "Galactus", "Green Goblin", "Doctor Octopus", "Kingpin",
        "Kraven the Hunter", "Mysterio", "Ultron", "Kang the Conqueror", "Two-Face",
        "Riddler", "Penguin", "Poison Ivy", "Scarecrow", "Supergirl", "Martian Manhunter",
        "Lobo", "Moon Knight", "Swamp Thing", "Doctor Fate", "Zatanna", "Plastic Man",
        "Booster Gold", "Black Canary", "Watchmen Rorschach", "Doctor Manhattan",
        "Spawn", "Invincible", "Omni-Man", "Homelander", "Hellboy", "Namor",
        "Shang-Chi", "She-Hulk", "Moon Girl", "Adam Warlock", "Nova", "Beta Ray Bill",
        "Taskmaster", "Bullseye", "Red Skull", "Baron Zemo", "Apocalypse", "Mr. Sinister",
        "Mephisto", "Gorr the God Butcher", "Knull", "Superboy-Prime", "Batman Who Laughs",
        "Hush", "Ra's al Ghul", "Solomon Grundy", "Mr. Freeze", "Clayface", "Killer Croc",
        "Black Manta", "Ocean Master", "Atrocitus", "Larfleeze", "Etrigan", "Deadman",
        "Spectre", "Orion", "Mister Miracle", "Big Barda", "Azrael", "Cassandra Cain"
    ]

    # Evitamos que se repitan los últimos 30 personajes publicados
    ultimos_usados = {normalizar_texto(p) for p in personajes_usados[-30:]}
    disponibles = [p for p in todos_los_personajes if normalizar_texto(p) not in ultimos_usados]

    if not disponibles:
        disponibles = todos_los_personajes[:]

    rng.shuffle(disponibles)
    return rng.choice(disponibles)

async def generar_guion(personajes_usados, historial_limitado):
    personaje_elegido = elegir_personaje_aleatorio(personajes_usados)

    formatos_disponibles = [
        {
            "nombre": "HISTORIA ÉPICA O PERTURBADORA DE UN CÓMIC",
            "instruccion": (
                f"Cuenta UNA ÚNICA HISTORIA REAL e impactante de los cómics protagonizada por {personaje_elegido}. "
                "Nárrala como un cuento adictivo de principio a fin: Escena 1 (Gancho brutal de lo que pasó), "
                "Escena 2 (Cómo empezó el problema), Escena 3 (El momento en que todo se complicó), "
                "Escena 4 (La decisión extrema o giro inesperado), Escena 5 (El clímax o desenlace salvaje) y "
                "Escena 6 (Consecuencia final y pregunta polémica para los comentarios)."
            )
        },
        {
            "nombre": "ENFRENTAMIENTO SALVAJE O HUMILLACIÓN HISTÓRICA",
            "instruccion": (
                f"Relata la pelea más brutal, épica o humillante que haya tenido {personaje_elegido} contra otro personaje muy famoso. "
                "Explica con total claridad por qué empezaron a pelear, qué truco o poder inesperado usó, "
                "cómo fue el golpe definitivo y cómo terminó el perdedor."
            )
        },
        {
            "nombre": "LA VERSIÓN MÁS ROTA, OSCURA O BIZARRA",
            "instruccion": (
                f"Habla sobre la versión alternativa más peligrosa, retorcida o absurdamente poderosa de {personaje_elegido} "
                "(o el día que perdió el control por completo). Explica paso a paso cómo se convirtió en eso, "
                "qué locuras hizo en ese universo y cómo lograron detenerlo (o si nadie pudo)."
            )
        },
        {
            "nombre": "3 MOMENTOS LOCOS Y REALES BIEN EXPLICADOS",
            "instruccion": (
                f"Cuenta 3 momentos súper curiosos, divertidos o salvajes de la historia de {personaje_elegido} que casi nadie conoce. "
                "Escena 1: Gancho general potente. Escenas 2 y 3: Primer momento bien explicado (qué pasó y cómo acabó). "
                "Escenas 4 y 5: Segundo momento brutal o absurdo con todo su contexto. "
                "Escena 6: Tercer dato explosivo rápido + pregunta para abrir debate en comentarios."
            )
        }
    ]
    formato = rng.choice(formatos_disponibles)

    prompt = f"""
ERES EL MEJOR CREADOR DE YOUTUBE SHORTS Y TIKTOK EN ESPAÑOL SOBRE CÓMICS, MARVEL Y DC.
Tus vídeos tienen millones de visitas porque hablas como un amigo humano apasionado, vas directo al grano, se te entiende todo a la primera y enganchas desde el segundo 1.

PERSONAJE OBLIGATORIO PROTAGONISTA: {personaje_elegido}
(Está terminantemente prohibido cambiar de protagonista. El campo "personaje" del JSON debe ser "{personaje_elegido}").

FORMATO DEL VÍDEO DE HOY: {formato["nombre"]}
INSTRUCCIÓN DE ESTRUCTURA: {formato["instruccion"]}

HISTORIAL DE VÍDEOS ANTERIORES (PROHIBIDO REPETIR ESTAS HISTORIAS O DATOS):
{historial_limitado if historial_limitado else 'Sin historial previo.'}

REGLAS DE ORO PARA QUE EL GUION SEA HUMANO, CLARO Y VIRAL:
1. CLARIDAD ABSOLUTA: Cualquier persona (incluso alguien que no lee cómics) debe entender la historia a la primera. No sueltes nombres raros de cómics en inglés ni tramas liosas sin explicar QUÉ pasó exactamente con palabras sencillas.
2. TONO 100% HUMANO Y NATURAL: Prohibido sonar como una IA o Wikipedia. Prohibido usar frases robóticas como "cabe destacar", "en el vasto universo", "fascinante", "icónico", "demostrando así" o "sin lugar a dudas". Usa expresiones naturales, directas y con ritmo ("Lo más loco es que...", "Pero aquí viene lo peor...", "El problema fue que...", "Al final...").
3. GANCHO LETAL EN LA ESCENA 1: La primera escena debe durar entre 12 y 18 palabras y soltar una bomba que obligue a quedarse a ver el vídeo (Ejemplo: "Hubo un día en el que *{personaje_elegido}* se hartó de ser el bueno y cruzó todos los límites.").
4. RITMO ÁGIL EN ESCENAS 2 A 6: Cada escena debe tener entre 16 y 25 palabras. Frases cortas, directas y conectadas entre sí para que no haya cortes bruscos.
5. CIERRE QUE GENERE COMENTARIOS (ESCENA 6): Termina la última frase con el desenlace y una pregunta rápida y directa al espectador para que la gente discuta en los comentarios.
6. PALABRAS DESTACADAS EN AMARILLO: En cada escena, encierra entre asteriscos (*PALABRA*) entre 2 y 3 palabras clave de alto impacto emocional (Ej: "Le destrozó el *ESCUDO* de un solo *GOLPE*."). Nunca pongas más de una palabra dentro del mismo par de asteriscos.
7. PROHIBIDO usar emojis de números (1️⃣, 2️⃣) o listas ("Curiosidad 1:", "Punto 2:").

DOBLE IMAGEN POR ESCENA (EN INGLÉS):
Cada escena tiene 2 imágenes dinámicas:
- tema_visual_1 y tema_visual_2: Qué acción o escena concreta se debe mostrar (en inglés).
- busqueda_internet_1 y busqueda_internet_2: Término corto y preciso en inglés para buscar la imagen en Bing.
- prompt_emergencia_1 y prompt_emergencia_2: Prompt visual detallado en inglés para generar el cómic por IA si falla el buscador.
"""
    schema = {
        "type": "object",
        "properties": {
            "personaje": {"type": "string"},
            "titulo_youtube": {"type": "string"},
            "descripcion_youtube": {"type": "string"},
            "resumen_curiosidades": {"type": "string", "description": "Breve frase resumiendo la historia o datos de este vídeo para no repetirlos a futuro"},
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
            print(f"\n🧠 GENERANDO GUION [{personaje_elegido} | {formato['nombre'][:28]}...] — INTENTO {intento + 1}/6")
            respuesta = client.chat.completions.create(
                model=MODELO_ELEGIDO,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.8,
                response_format={"type": "json_schema", "json_schema": {"name": "guion_avanzado", "strict": True, "schema": schema}}
            )
            datos = extraer_json(respuesta.choices[0].message.content)
            if validar_guion(datos):
                datos["personaje"] = personaje_elegido
                return datos
            await asyncio.sleep(2)
        except Exception as e:
            print(f"   [!] Reintentando generación de guion: {e}")
            await asyncio.sleep(4)
    return None


# ============================================================
# SUBTÍTULOS DINÁMICOS DE 1 O 2 PALABRAS
# ============================================================

def dividir_en_chunks_dinamicos(texto):
    """
    Divide el texto en bloques ultra dinámicos de 1 o 2 palabras.
    - Si una palabra está destacada con *...* o es muy larga (>= 8 letras), va sola (1 palabra)
      salvo que vaya precedida por un conector corto (ej: 'el *JOKER*').
    - Las palabras conectoras cortas siempre se agrupan con la siguiente para dar fluidez.
    """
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

        # Si es la última palabra, va sola
        if i == n - 1:
            chunks.append(p_actual)
            break

        p_sig = palabras[i + 1]
        limpia_sig = re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", p_sig).lower()

        # Si la palabra actual tiene asterisco o es muy larga (>= 8 letras), impacta más sola (1 palabra)
        if ("*" in p_actual or len(limpia_actual) >= 8) and limpia_actual not in conectores_cortos:
            chunks.append(p_actual)
            i += 1
        # Si la actual es un conector corto, la unimos sí o sí con la siguiente (2 palabras)
        elif limpia_actual in conectores_cortos:
            chunks.append(f"{p_actual} {p_sig}")
            i += 2
        # Si la siguiente tiene asterisco o es muy larga, dejamos la actual sola para que la siguiente brille sola
        elif "*" in p_sig or len(limpia_sig) >= 9:
            chunks.append(p_actual)
            i += 1
        # En el resto de casos normales, agrupamos de 2 en 2 palabras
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

def cargar_fuente(texto, max_width=660, es_apertura=False):
    canvas = Image.new("RGB", (720, 200))
    draw = ImageDraw.Draw(canvas)
    max_size = 105 if es_apertura else 90
    min_size = 52 if es_apertura else 44

    for tamaño in range(max_size, min_size, -2):
        for ruta in obtener_fuentes():
            try:
                font = ImageFont.truetype(ruta, tamaño)
                bbox = draw.textbbox((0, 0), texto, font=font)
                if (bbox[2] - bbox[0]) <= max_width: return font
            except Exception: continue
    return ImageFont.load_default()

def crear_subtitulo_rich_text(texto_crudo, indice, es_apertura=False):
    texto_limpio = texto_crudo.replace("*", "")
    lineas_prueba = textwrap.wrap(texto_limpio, width=16) or [texto_limpio]
    linea_mas_larga = max(lineas_prueba, key=len)
    
    font = cargar_fuente(linea_mas_larga, max_width=660, es_apertura=es_apertura)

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
        if current_w + w <= 660 or not current_line:
            current_line.append(t)
            current_w += w + space_width
        else:
            lines.append(current_line)
            current_line = [t]
            current_w = w + space_width
    if current_line: lines.append(current_line)

    alturas = []
    for line in lines:
        bbox = draw.textbbox((0, 0), " ".join([t["text"] for t in line]), font=font, stroke_width=7)
        alturas.append(bbox[3] - bbox[1])
        
    y = (350 - (sum(alturas) + (len(lines) - 1) * 15)) // 2

    for i, line in enumerate(lines):
        line_w = draw.textlength(" ".join([t["text"] for t in line]), font=font)
        x = (720 - line_w) / 2
        for t in line:
            draw.text((x, y), t["text"], font=font, fill=t["color"], stroke_width=7, stroke_fill="black")
            x += draw.textlength(t["text"], font=font) + space_width
        y += alturas[i] + 15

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
            scale = 1.18 - (t / 0.12) * 0.18 if t < 0.12 else 1.0
            new_w, new_h = int(720 * scale), int(350 * scale)
            res = self.img_pil.resize((new_w, new_h), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (720, 350), (0,0,0))
            canvas.paste(res.convert("RGB"), ((720-new_w)//2, (350-new_h)//2))
            return np.array(canvas)

        def make_mask_frame(t):
            scale = 1.18 - (t / 0.12) * 0.18 if t < 0.12 else 1.0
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
    print("🚀 INICIANDO BOT FRIKI (EDICIÓN DINÁMICA PRO)")
    print("========================================")

    personajes_usados, historial_limitado = cargar_historial()
    print(f"\n1. Historial TXT cargado: {len(personajes_usados)} vídeos registrados.")
    
    datos = await generar_guion(personajes_usados, historial_limitado)
    if not datos:
        print("❌ No se pudo generar un guion válido.")
        return

    personaje, titulo, descripcion = datos["personaje"], datos["titulo_youtube"], datos["descripcion_youtube"]
    resumen_historial = datos.get("resumen_curiosidades", "Historia sobre " + personaje)
    escenas = datos["escenas"]
    
    print("\n✅ GUION LISTO")
    print(f"   Personaje elegido al azar: {personaje}\n   Título: {titulo}")

    clips, hashes_usados, urls_usadas = [], set(), set()

    for i, escena in enumerate(escenas):
        es_apertura = (i == 0)
        print(f"\n--- ESCENA {i + 1}/6 ---")
        
        # VOZ CON REINTENTOS DE SEGURIDAD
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

    publicado = subir_a_youtube(ruta_final, titulo, descripcion)
    if publicado:
        guardar_historial(personaje, titulo, resumen_historial)
        print("✅ Historial TXT actualizado con la nueva estructura.")

if __name__ == "__main__":
    asyncio.run(main())