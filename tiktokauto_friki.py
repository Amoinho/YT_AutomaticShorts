import os
import json
import asyncio
import inspect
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
# TEXTO, VOZ Y SINCRONIZACIÓN EXACTA DE SUBTÍTULOS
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
        "Knull": "Nul", "Onslaught": "Ónslot",
        "What If": "Uát If", "DCeased": "Disíst"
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

async def generar_voz_con_tiempos(texto_limpio_audio, ruta_audio):
    sig = inspect.signature(edge_tts.Communicate.__init__)
    kwargs = {
        "text": texto_limpio_audio,
        "voice": "es-ES-AlvaroNeural",
        "rate": "+16%",
        "pitch": "+0Hz",
        "volume": "+25%"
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
                    palabra_txt = msg.get("text", "")
                    marcas_palabras.append({
                        "start": inicio_seg,
                        "end": inicio_seg + dur_seg,
                        "text": palabra_txt
                    })

            if not audio_bytes:
                raise RuntimeError("Audio vacío recibido de Edge-TTS.")

            with open(ruta_audio, "wb") as f:
                f.write(audio_bytes)

            return marcas_palabras
        except Exception as e:
            if intento_voz == 3:
                raise e
            await asyncio.sleep(2 * (intento_voz + 1))
    return []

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
                dur = max(0.06, t_fin - t_ini)
                tiempos_finales.append((t_ini, dur))
            return tiempos_finales

    duracion_hablada = max(duracion_total - 0.08, duracion_total * 0.95)
    pesos = []
    for idx_c, c in enumerate(chunks):
        limpio = c.replace("*", "").strip()
        letras = len(re.sub(r"[^\wáéíóúüñÁÉÍÓÚÜÑ]", "", limpio))
        peso = max(letras, 2)
        if idx_c < n_chunks - 1:
            if any(p in limpio for p in [".", "!", "?", ":", "…"]):
                peso += 6.0
            elif any(p in limpio for p in [",", ";", "—", "-"]):
                peso += 3.2
        pesos.append(peso)

    total_pesos = sum(pesos)
    tiempos_finales = []
    t_actual = 0.0
    for k, p in enumerate(pesos):
        if k == n_chunks - 1:
            dur = max(0.08, duracion_total - t_actual)
        else:
            dur = duracion_hablada * (p / total_pesos)
        tiempos_finales.append((t_actual, dur))
        t_actual += dur

    return tiempos_finales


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
# YOUTUBE (CON METADATOS SEO PARA CURIOSGEEKERAS)
# ============================================================

def subir_a_youtube(ruta_video, titulo, descripcion, personaje):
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

    tags_seo = [
        personaje,
        f"{personaje} comics",
        f"curiosidades de {personaje}",
        "Marvel",
        "DC Comics",
        "Comics en español",
        "Superheroes",
        "Curiosidades de comics",
        "What If Marvel",
        "Secretos de Marvel",
        "CuriosGeekeras",
        "Shorts"
    ]

    descripcion_completa = (
        f"{descripcion}\n\n"
        f"¿Qué opinas sobre esta historia de {personaje}? ¡Déjalo en los comentarios y suscríbete a CuriosGeekeras para más secretos de Marvel y DC!\n\n"
        f"#Shorts #Marvel #DC #Comics #{personaje.replace(' ', '').replace('-', '')} #Superheroes #Curiosidades"
    )

    try:
        print("   [+] Subiendo a YouTube (CuriosGeekeras)...")
        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": titulo[:100],
                    "description": descripcion_completa,
                    "tags": tags_seo,
                    "defaultLanguage": "es",
                    "defaultAudioLanguage": "es",
                    "categoryId": "24"
                },
                "status": {
                    "privacyStatus": "public",
                    "selfDeclaredMadeForKids": False
                }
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
# IMÁGENES (INTACTO)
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

    if es_famoso:
        formatos_famosos = [
            {
                "nombre": "¿QUÉ PASARÍA SI...? (WHAT IF / VIRUS ZOMBIE / EXTERMINIO)",
                "enfoque": (
                    f"Plantea un escenario de '¿Qué pasaría si {personaje_fijado}...?' (basado en cómics reales tipo What If, Elseworlds, Marvel Zombies, DCeased, o donde decide acabar con todo su universo). "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Abre con la pregunta directa ('¿Qué pasaría si...?' o 'El día que se infectó/enloqueció...'). "
                    "Escena 2: Explica cómo ocurrió ese cambio o infección. "
                    "Escena 3: Quiénes fueron sus primeras víctimas o qué hizo con su poder. "
                    "Escena 4: Cómo intentaron frenarlo los demás héroes y por qué fallaron. "
                    "Escena 5: El desenlace brutal de ese universo. "
                    "Escena 6: Cómo terminó todo y pregunta al espectador quién habría podido pararlo."
                )
            },
            {
                "nombre": "¿QUÉ PASARÍA SI SE ENFRENTARAN? (DUELO AL LÍMITE)",
                "enfoque": (
                    f"Plantea un enfrentamiento brutal ('¿Qué pasaría si {personaje_fijado} peleara a muerte contra [un rival inesperado o de la competencia]?'). "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Plantea el duelo directo y por qué chocarían. "
                    "Escena 2: Cómo empezaría el combate y quién tendría la ventaja inicial. "
                    "Escena 3: El contraataque y cómo chocan sus habilidades específicas. "
                    "Escena 4: El punto crítico donde uno de los dos saca su as bajo la manga o su poder prohibido. "
                    "Escena 5: Quién ganaría de forma definitiva (o qué pasó en el cómic donde se enfrentaron). "
                    "Escena 6: Veredicto final y pregunta a los comentarios quién ganaría según ellos."
                )
            },
            {
                "nombre": "CURIOSIDADES SOBRE EL PERSONAJE",
                "enfoque": (
                    f"Narra curiosidades y datos reales de los cómics de {personaje_fijado} (cosas curiosas que no todos saben pero son curiosidades de cómics o guiños a las películas o guiños en otras series y cosas de este estilo). "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Gancho potente sobre los secretos ocultos del personaje. "
                    "Escenas 2 y 3: Primera gran curiosidad explicada de principio a fin (qué es y por qué ocurrió). "
                    "Escenas 4 y 5: Segunda curiosidad o guiño de cine/cómics súper bien explicado para que cualquiera lo entienda. "
                    "Escena 6: Tercer dato rápido sorprendente y pregunta para los comentarios."
                )
            },
            {
                "nombre": "HISTORIA OSCURA O PERTURBADORA DE UN CÓMIC",
                "enfoque": (
                    f"Cuenta UNA ÚNICA historia aterradora o extrema que vivió {personaje_fijado} en un cómic oficial. "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Gancho dejando claro qué locura ocurrió. "
                    "Escena 2: Cómo empezó todo y quién causó el problema. "
                    "Escena 3: Qué pasó después y cómo empeoró la situación. "
                    "Escena 4: El momento más duro o extremo que tuvo que hacer el protagonista. "
                    "Escena 5: Cómo se resolvió la historia. "
                    "Escena 6: La secuela final y pregunta de debate."
                )
            },
            {
                "nombre": "LA VERSIÓN ALTERNATIVA MÁS ROTA Y PELIGROSA",
                "enfoque": (
                    f"Cuenta la historia de la versión multiversal más poderosa o retorcida de {personaje_fijado}. "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Presenta cómo se llama esta versión y por qué es tan temida. "
                    "Escena 2: Explica el suceso exacto que lo transformó en eso. "
                    "Escena 3: Qué nuevos poderes o habilidades desbloqueó. "
                    "Escena 4: La mayor atrocidad o hazaña que cometió en su universo. "
                    "Escena 5: Cómo lograron derrotarlo (o si nadie pudo). "
                    "Escena 6: Conclusión y pregunta para los comentarios."
                )
            },
            
            {
                "nombre": "EL MOMENTO MÁS TRÁGICO O TRAICIÓN HISTÓRICA",
                "enfoque": (
                    f"Relata el día que {personaje_fijado} sufrió su peor traición o su momento más desgarrador en los cómics. "
                    "HILO CONDUCTOR OBLIGATORIO: "
                    "Escena 1: Gancho emocional sobre el peor día de su vida. "
                    "Escena 2: El contexto previo (quién estaba involucrado y por qué confiaba en él/ella). "
                    "Escena 3: El momento exacto de la traición o tragedia. "
                    "Escena 4: La reacción inmediata de {personaje_fijado}. "
                    "Escena 5: Cómo cobró venganza o cómo le afectó después. "
                    "Escena 6: Reflexión final y pregunta a la audiencia."
                )
            },
            {
                "nombre": "MOMENTO ABSURDO O BIZARRO QUE ES 100% CANON",
                "enfoque": (
                    f"Cuenta una historia ridícula, divertida o surrealista que le pasó de verdad a {personaje_fijado} en los cómics. "
                    "HILO CONDUCTOR OBLIGATORIO: Explica claramente qué situación absurda se dio, por qué llegó a ese punto, qué hizo exactamente y cómo terminó todo."
                )
            }
        ]
        formato = rng.choice(formatos_famosos)
        instruccion_personaje = f"""
REGLA OBLIGATORIA DE PROTAGONISTA (75% FAMOSOS):
- El vídeo DEBE ser 100% sobre: {personaje_fijado}.
- El campo "personaje" en tu JSON debe ser exactamente "{personaje_fijado}".
"""
    else:
        formato = {
            "nombre": "DESCUBRIENDO AL PERSONAJE SECRETO (PRESENTACIÓN Y PODERES)",
            "enfoque": (
                "Como la mayoría de la audiencia NO conoce a este personaje, el vídeo debe PRESENTARLO desde cero de forma súper atractiva y ordenada. "
                "HILO CONDUCTOR OBLIGATORIO ESCENA POR ESCENA: "
                "Escena 1 (Presentación Gancho): Preséntalo directamente ('Este es [Nombre], el mutante/héroe/villano de Marvel/DC capaz de [su poder más loco]'). "
                "Escena 2 (Origen y Debut): Explica de forma súper clara quién es, cuándo apareció en los cómics y cómo obtuvo sus poderes. "
                "Escena 3 (Habilidades al detalle): Explica cómo funcionan exactamente sus habilidades y por qué son tan especiales, raras o peligrosas. "
                "Escena 4 (Su momento más épico): Cuenta la vez que hizo algo increíble o puso en jaque a personajes muy famosos. "
                "Escena 5 (Dato curioso o debilidad): Cuenta una curiosidad brutal sobre su historia o una limitación loca de su poder. "
                "Escena 6 (Cierre y Debate): Pregunta al espectador si ya lo conocía o si cree que debería salir en el cine."
            )
        }
        instruccion_personaje = """
REGLA OBLIGATORIA DE PROTAGONISTA (25% PRESENTACIÓN DE PERSONAJE POCO CONOCIDO):
- Elige OBLIGATORIAMENTE a un personaje de Marvel o DC que sea POCO CONOCIDO, un mutante olvidado, un ser cósmico extraño, un villano secundario o un héroe de culto.
- PROHIBIDO elegir a cualquiera de los famosos habituales (nada de Spider-Man, Batman, Superman, Iron Man, Wolverine, Joker, Hulk, Thor, Deadpool, etc.).
- ¡NO TE DAMOS EJEMPLOS para no condicionarte! Elige tú libremente del catálogo profundo de Marvel o DC y pon su nombre exacto en el campo "personaje".
"""

    prompt = f"""
ERES EL MEJOR NARRADOR HUMANO DE YOUTUBE SHORTS Y TIKTOK EN ESPAÑOL SOBRE CÓMICS (MARVEL Y DC).
Tu mayor virtud es que CUALQUIER PERSONA entiende tus vídeos a la primera: cuentas todo con un orden impecable, sin saltos bruscos, explicando quién hace qué y por qué pasa cada cosa.

{instruccion_personaje}

FORMATO DEL VÍDEO: {formato["nombre"]}
ESTRUCTURA Y HILO CONDUCTOR OBLIGATORIO: {formato["enfoque"]}

HISTORIAL PREVIO (PROHIBIDO REPETIR ESTOS HECHOS O ESCENAS):
{historial_filtrado}

REGLAS DE ORO PARA QUE EL HILO NARRATIVO SEA PERFECTO Y HUMANO:
1. QUE SE ENTIENDA LA HISTORIA DE PRINCIPIO A FIN: Prohibido soltar frases sueltas sin contexto. Cada escena debe continuar de forma lógica la frase de la escena anterior (Causa -> Consecuencia). El espectador siempre debe saber de qué cómic, situación o poder le estás hablando.
2. NATURALIDAD 100% HUMANA: Habla como se lo contarías a un amigo en persona. Prohibido usar frases de IA como "cabe mencionar", "fascinante", "icónico", "en el vasto universo", "sin lugar a dudas" o "demostrando así". Usa conectores conversacionales claros ("Todo empezó cuando...", "El problema es que...", "Por culpa de esto...", "Y lo más loco es que...").
3. LONGITUD Y RITMO:
   - Escena 1: Entre 13 y 19 palabras. Directa al grano para enganchar.
   - Escenas 2 a 6: Entre 16 y 24 palabras por escena. Oraciones bien construidas, naturales y fáciles de seguir.
4. PALABRAS DESTACADAS EN AMARILLO: Encierra entre asteriscos (*PALABRA*) entre 1 y 2 palabras clave por escena (Ejemplo: "Este es el mutante más *PELIGROSO*."). Nunca metas más de una palabra dentro del mismo par de asteriscos.
5. PROHIBIDO usar emojis de números (1️⃣, 2️⃣) o viñetas ("Punto 1:", "Curiosidad 2:").
6. El idioma del guion tiene que ser el ESPAÑOL ya que es para un canal de Youtube español.  
7. que todos los datos sean VERDADEROS Y CONTRASTADOS no inventes nada que no ses real o no pase en los comics

DOBLE IMAGEN POR ESCENA (EN INGLÉS):
Rellena para cada escena 2 imágenes que ilustren exactamente lo que se dice en esa frase:
- tema_visual_1 y tema_visual_2: Descripción visual clara en inglés.
- busqueda_internet_1 y busqueda_internet_2: Término de búsqueda corto en inglés para Bing Images.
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
            pers_debug = personaje_fijado if es_famoso else "25% Presentación Nicho"
            print(f"\n🧠 GENERANDO GUION [{pers_debug} | {formato['nombre'][:28]}...] — INTENTO {intento + 1}/6")
            respuesta = client.chat.completions.create(
                model=MODELO_ELEGIDO,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.78,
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
# SUBTÍTULOS DINÁMICOS DE 1 O 2 PALABRAS (INTACTO)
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
    print("🚀 INICIANDO BOT CURIOSGEEKERAS (EDICIÓN MONETIZACIÓN)")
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
        
        # VOZ EDGE-TTS CON CAPTURA EXACTA DE TIEMPOS POR PALABRA
        texto = escena["texto"]
        ruta_audio = f"cache/audio_{i}.mp3"
        print("🎙️ Generando voz y sincronizando tiempos...")
        texto_limpio_audio = limpiar_texto_para_voz(texto)
        
        marcas_palabras = await generar_voz_con_tiempos(texto_limpio_audio, ruta_audio)
        
        audio_voz = AudioFileClip(ruta_audio)
        
        try:
            audio_voz = audio_voz.with_volume_scaled(1.5)
        except AttributeError:
            audio_voz = audio_voz.volumex(1.5)
            
        # ELIMINAR SILENCIO MUERTO AL FINAL DE LA ESCENA PARA SUBIR RETENCIÓN (+80%)
        duracion_original = audio_voz.duration
        duracion_total = max(1.0, duracion_original - 0.12)
        if duracion_original > 1.2:
            audio_voz = audio_voz.subclipped(0, duracion_total)
            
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

        # SFX: IMPACTO EN APERTURA (i == 0) + MICRO-TRANSICIÓN SUTIL EN MITAD DEL VÍDEO (i == 3)
        audios_escena = [audio_voz]
        
        if i == 0:
            ruta_sfx = obtener_sfx()
            if ruta_sfx:
                try: 
                    sfx_clip = AudioFileClip(ruta_sfx).with_volume_scaled(0.55)
                    if sfx_clip.duration > min(1.5, duracion_total):
                        sfx_clip = sfx_clip.subclipped(0, min(1.5, duracion_total))
                    audios_escena.append(sfx_clip)
                    print("   🔊 SFX inicial de impacto añadido.")
                except Exception: pass
        elif i == 3:
            ruta_sfx_mid = obtener_sfx()
            if ruta_sfx_mid:
                try:
                    # Recortado a 0.45s y al 18% de volumen para que nunca suene un ruido largo o molesto
                    sfx_mid = AudioFileClip(ruta_sfx_mid).with_volume_scaled(0.18)
                    dur_corte = min(0.45, sfx_mid.duration, duracion_total)
                    sfx_mid = sfx_mid.subclipped(0, dur_corte)
                    audios_escena.append(sfx_mid)
                    print("   🔉 Micro-SFX de transición añadido en Escena 4.")
                except Exception: pass

        audio_final_escena = CompositeAudioClip(audios_escena)

        # SUBTÍTULOS DINÁMICOS DE 1 O 2 PALABRAS SINCRONIZADOS AL MILISEGUNDO
        chunks = dividir_en_chunks_dinamicos(texto)
        tiempos_chunks = calcular_tiempos_subtitulos(chunks, marcas_palabras, duracion_total)

        pos_y = 380 if es_apertura else 730
        
        for n, chunk in enumerate(chunks):
            t_inicio_sub, duracion_chunk = tiempos_chunks[n]
            ruta_subtitulo = crear_subtitulo_rich_text(chunk, f"{i}_{n}", es_apertura)
            sub_clip = PopInSubtitleClip(ruta_subtitulo, duracion_chunk).with_start(t_inicio_sub).with_position(("center", pos_y))
            elementos.append(sub_clip)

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

    publicado, video_id = subir_a_youtube(ruta_final, titulo, descripcion, personaje)
    if publicado:
        guardar_historial(personaje, titulo, escenas, video_id=video_id)
        print("✅ Historial TXT actualizado con la nueva estructura detallada por escenas.")
    else:
        guardar_historial(personaje, titulo, escenas, video_id="Prueba_Local")
        print("ℹ️ Vídeo generado localmente y registrado en el historial TXT.")

if __name__ == "__main__":
    asyncio.run(main())