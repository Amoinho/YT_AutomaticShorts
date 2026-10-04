import os
import json
import asyncio
import urllib.parse
import requests
import random
import edge_tts
import textwrap
import re
from PIL import Image, ImageDraw, ImageFont

from groq import Groq

try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip, AudioFileClip, concatenate_videoclips, 
    CompositeVideoClip, CompositeAudioClip
)

# --- 1. CONFIGURACIÓN DEL CEREBRO (GROQ) ---
GROQ_API_KEY = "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"
client = Groq(api_key=GROQ_API_KEY)
MODELO_ELEGIDO = "openai/gpt-oss-120b"

# --- CREAR CARPETAS Y VACIAR CACHÉ ANTIGUA ---
os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)

def limpiar_directorio(ruta):
    if os.path.exists(ruta):
        for archivo in os.listdir(ruta):
            ruta_archivo = os.path.join(ruta, archivo)
            if os.path.isfile(ruta_archivo):
                try:
                    os.remove(ruta_archivo)
                except:
                    pass

# Vaciamos la caché al arrancar para no reciclar imágenes viejas nunca más
limpiar_directorio("cache")
limpiar_directorio("video")

# --- MOTOR DE MÚSICA DE APPLE ---
def obtener_musica_friki():
    busqueda = "epic superhero soundtrack"
    url_api = f"https://itunes.apple.com/search?term={urllib.parse.quote(busqueda)}&media=music&entity=song&limit=30"
    try:
        r = requests.get(url_api, timeout=10)
        datos = r.json()
        if datos.get("resultCount", 0) > 0:
            for pista in random.sample(datos["results"], min(30, datos["resultCount"])):
                if "previewUrl" in pista: return pista["previewUrl"]
    except:
        pass
    return None

# --- FUNCIÓN DE SUBIDA A YOUTUBE (NATIVA Y SIN SELENIUM) ---
def subir_a_youtube(ruta_video, titulo, descripcion):
    try:
        import googleapiclient.discovery
        from googleapiclient.http import MediaFileUpload
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        import pickle
    except ImportError:
        print("   [!] Faltan librerías. Ejecuta: pip install google-api-python-client google-auth-oauthlib")
        return

    print("   [+] Conectando con la API de YouTube...")
    SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
    credentials = None

    if os.path.exists("token_youtube.pickle"):
        with open("token_youtube.pickle", "rb") as token:
            credentials = pickle.load(token)

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            if not os.path.exists("client_secrets.json"):
                print("   [!] ERROR: Falta el archivo 'client_secrets.json' en la carpeta del bot.")
                return
            flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
            credentials = flow.run_local_server(port=0)
        with open("token_youtube.pickle", "wb") as token:
            pickle.dump(credentials, token)

    youtube = googleapiclient.discovery.build("youtube", "v3", credentials=credentials)

    print("   [+] Subiendo archivo a YouTube Shorts...")
    try:
        request = youtube.videos().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": titulo,
                    "description": descripcion + "\n\n#Shorts #marvel #dc #curiosidades #comics",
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
        print(f"🎉 ¡VÍDEO PUBLICADO EN YOUTUBE SHORTS! Enlace: https://youtube.com/shorts/{response['id']}")
    except Exception as e:
        print(f"   [!] Error de la API de YouTube: {e}")

# --- FUNCIONES DE IMAGEN ---
def adaptar_imagen_a_tiktok(ruta_imagen):
    try:
        img = Image.open(ruta_imagen)
        if img.mode != 'RGB': img = img.convert('RGB')
        target_ratio = 720 / 1280
        w, h = img.size
        img_ratio = w / h
        if img_ratio > target_ratio:
            new_w = int(target_ratio * h)
            offset = (w - new_w) // 2
            img = img.crop((offset, 0, offset + new_w, h))
        else:
            new_h = int(w / target_ratio)
            offset = (h - new_h) // 2
            img = img.crop((0, offset, w, offset + new_h))
        img = img.resize((720, 1280), Image.Resampling.LANCZOS)
        img.save(ruta_imagen)
        return True
    except:
        return False

def crear_imagen_subtitulo(texto, indice):
    img = Image.new('RGBA', (720, 400), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    try: font = ImageFont.truetype("impact.ttf", 50)
    except: font = ImageFont.load_default()
        
    lineas = textwrap.wrap(texto, width=24)
    y = 10
    for linea in lineas:
        bbox = draw.textbbox((0, 0), linea, font=font)
        w = bbox[2] - bbox[0]
        x = (720 - w) / 2
        for adj_x in range(-3, 4):
            for adj_y in range(-3, 4):
                draw.text((x + adj_x, y + adj_y), linea, font=font, fill="black")
        draw.text((x, y), linea, font=font, fill="#FFEA00")
        y += (bbox[3] - bbox[1]) + 15
        
    ruta_sub = f"cache/subtitulo_{indice}.png"
    img.save(ruta_sub)
    return ruta_sub

def extraer_json(texto):
    try:
        texto_limpio = texto.replace("```json", "").replace("```", "").strip()
        return json.loads(texto_limpio)
    except:
        match = re.search(r'\{.*\}', texto, re.DOTALL)
        if match:
            try: return json.loads(match.group(0))
            except: pass
    return None

async def main():
    print("1. Revisando el historial friki...")
    
    ruta_historial = "historial/historial_friki.txt"
    temas_usados = ""
    if os.path.exists(ruta_historial):
        with open(ruta_historial, "r", encoding="utf-8") as f:
            temas_usados = f.read()
            
    if not temas_usados:
        temas_usados = "Ninguno todavía. Elige cualquier personaje."
    
    prompt = f"""
    Eres un experto absoluto en cómics, Marvel, DC y cultura friki profunda. Crea el guion para un vídeo corto.
    
    HISTORIAL DE VÍDEOS YA HECHOS (NO repitas estas temáticas o curiosidades):
    {temas_usados}
    
    REGLA VITAL: Las curiosidades DEBEN ser datos oscuros, extraños o muy profundos de los cómics. 
    Prohibido usar datos típicos de las películas que todo el mundo sabe. Busca sorprender de verdad a los verdaderos fans.
    Prohibido enumerar o decir números (no digas "uno", "primera curiosidad", "número dos"). Cuéntalas de forma fluida y natural (ej: "Sabías que...", "En una ocasión...", "Además...").
    
    El vídeo DEBE tener exactamente 7 escenas:
    1. Introducción: "Cosas que no sabías sobre [Personaje]."
    2. Un dato oscuro e impactante (sin numerar).
    3. Un dato muy extraño de los cómics (sin numerar).
    4. Un dato profundo o perturbador (sin numerar).
    5. Otro dato desconocido (sin numerar).
    6. Último dato increíble (sin numerar).
    7. Despedida: "¡Comenta quién quieres que sea el siguiente y sígueme para más!"
    
    Devuelve ÚNICAMENTE un JSON con esta estructura exacta y nada de texto extra:
    {{
      "personaje": "Nombre del personaje",
      "descripcion_yt": "Título pegadizo para YouTube con hashtags (#marvel #dc)",
      "resumen_curiosidades": "Resumen muy breve de los 5 datos oscuros",
      "escenas": [
        {{
          "texto": "Frase que dirá la voz en off en español (sin números).",
          "busqueda_internet": "3-4 palabras clave EN INGLÉS incluyendo el nombre del personaje (ej: Spiderman comic art)",
          "prompt_emergencia": "English description ONLY including character name. Comic book art style, highly detailed."
        }}
      ]
    }}
    """
    
    datos = None
    for intento in range(5):
        try:
            print(f"-> Generando guion con {MODELO_ELEGIDO} (Intento {intento+1}/5)...")
            chat_completion = client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=MODELO_ELEGIDO,
                temperature=0.8,
            )
            datos = extraer_json(chat_completion.choices[0].message.content)
            if datos: break 
        except:
            await asyncio.sleep(5)
            
    if not datos:
        print("\n❌ Error crítico: La IA no pudo generar un formato correcto.")
        return
        
    personaje = datos.get("personaje", "Superheroe")
    descripcion_yt = datos.get("descripcion_yt", f"Cosas que no sabías sobre {personaje} #parati #foryou #friki")
    titulo_limpio = re.sub(r'[\\/*?:"<>|]', "", personaje).replace(" ", "_")
        
    print(f"\n¡Guion listo! Personaje: {personaje}")
    
    if len(datos["escenas"]) >= 7:
        datos["escenas"][6]["busqueda_internet"] = f"{personaje} comic art wallpaper"
        datos["escenas"][6]["prompt_emergencia"] = f"Epic portrait of {personaje} from comic books, highly detailed"

    clips_de_video = [] 
    
    for i, escena in enumerate(datos["escenas"]):
        print(f"\n--- Preparando escena {i+1}/7 ---")
        texto = escena["texto"]
        
        archivo_audio = f"cache/audio_{i}.mp3"
        archivo_imagen = f"cache/imagen_{i}.jpg"
        
        print(f"Grabando voz...")
        comunicador = edge_tts.Communicate(texto, "es-ES-AlvaroNeural", rate="+10%", pitch="+0Hz")
        await comunicador.save(archivo_audio)
        
        imagen_descargada = False
        print(f"Buscando arte oficial en internet: '{escena['busqueda_internet']}'...")
        
        # INTENTO 1: DuckDuckGo blindado con reintentos para GitHub
        for intento_red in range(3):
            try:
                await asyncio.sleep(2)
                buscador = DDGS()
                resultados = list(buscador.images(escena["busqueda_internet"] + " comic art", max_results=10))
                resultados_fiables = resultados[2:] if len(resultados) > 2 else resultados
                
                for res in resultados_fiables:
                    url_foto = res.get("image")
                    if any(bad in url_foto.lower() for bad in ["news", "blog", "advert", "banner", "poster", "cinema"]):
                        continue
                    try:
                        r = requests.get(url_foto, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
                        if r.status_code == 200 and len(r.content) > 5000:
                            with open(archivo_imagen, "wb") as f: f.write(r.content)
                            if adaptar_imagen_a_tiktok(archivo_imagen):
                                imagen_descargada = True
                                print("   [+] ¡Imagen filtrada y adaptada correctamente!")
                                break
                    except: continue 
                if imagen_descargada:
                    break
            except: 
                print(f"   [!] GitHub bloqueó DuckDuckGo (Intento {intento_red+1}/3)... reintentando.")
                await asyncio.sleep(3)
            
        # INTENTO 2: IA Pollinations mejorada y con más tiempo de espera
        if not imagen_descargada:
            print("   [+] Plan B: Generando arte con IA...")
            prompt_mejorado = escena['prompt_emergencia'] + ", high quality comic book masterpiece, vibrant colors, highly detailed"
            url_img = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt_mejorado)}?width=720&height=1280&nologo=true&model=flux"
            
            for intento_ia in range(5):
                try:
                    r = requests.get(url_img, timeout=25)
                    if r.status_code == 200 and len(r.content) > 10000:
                        with open(archivo_imagen, "wb") as f: f.write(r.content)
                        if adaptar_imagen_a_tiktok(archivo_imagen):
                            imagen_descargada = True
                            print("   [+] ¡IA generada con éxito!")
                            break
                except: 
                    print(f"   [!] La IA tardó demasiado (Intento {intento_ia+1}/5)... reintentando.")
                    await asyncio.sleep(2)
        
        # Si a pesar de todo falla, se salta (como en tu local), pero con los reintentos es casi imposible.
        if not imagen_descargada: 
            print("   [!] Imposible conseguir imagen. Saltando curiosidad...")
            continue
            
        # --- SUBTÍTULOS DINÁMICOS (CADA ~3 PALABRAS) COMO EN LOCAL ---
        clip_audio = AudioFileClip(archivo_audio)
        duracion_total = clip_audio.duration
        
        palabras = texto.split()
        chunks = [' '.join(palabras[j:j+3]) for j in range(0, len(palabras), 3)]
        if not chunks:
            chunks = [texto]
            
        palabras_totales = max(len(palabras), 1)
        elementos_escena = [ImageClip(archivo_imagen).with_duration(duracion_total)]
        
        tiempo_actual = 0
        for idx_c, chunk in enumerate(chunks):
            num_pal_chunk = len(chunk.split())
            duracion_chunk = duracion_total * (num_pal_chunk / palabras_totales)
            
            ruta_sub = crear_imagen_subtitulo(chunk, f"{i}_{idx_c}")
            clip_sub = (ImageClip(ruta_sub)
                        .with_duration(duracion_chunk)
                        .with_start(tiempo_actual)
                        .with_position(('center', 800)))
            elementos_escena.append(clip_sub)
            tiempo_actual += duracion_chunk
            
        clip_escena = CompositeVideoClip(elementos_escena).with_audio(clip_audio)
        clips_de_video.append(clip_escena)

    if len(clips_de_video) > 0:
        print("\n¡Ensamblando el vídeo final...")
        video_final = concatenate_videoclips(clips_de_video, method="compose")
        
        print("Buscando música épica de fondo...")
        url_musica = obtener_musica_friki()
        ruta_musica = "cache/musica_fondo.mp3"
        clip_musica = None
        
        if url_musica:
            try:
                r_musica = requests.get(url_musica, timeout=10)
                if r_musica.status_code == 200:
                    with open(ruta_musica, "wb") as f: f.write(r_musica.content)
                    clip_musica = AudioFileClip(ruta_musica)
                    duracion_video = video_final.duration
                    bloques = []
                    duracion_acumulada = 0
                    while duracion_acumulada < duracion_video:
                        bloques.append(clip_musica)
                        duracion_acumulada += clip_musica.duration
                    if len(bloques) > 1:
                        from moviepy import concatenate_audioclips
                        clip_musica = concatenate_audioclips(bloques)
                    clip_musica = clip_musica.with_duration(duracion_video).with_volume_scaled(0.04)
                    video_final = video_final.with_audio(CompositeAudioClip([video_final.audio, clip_musica]))
            except: pass

        id_unico = random.randint(100, 999)
        ruta_video_final = os.path.abspath(f"video/Secretos_{titulo_limpio}_{id_unico}.mp4")
        
        print(f"Renderizando {ruta_video_final} ...")
        video_final.write_videofile(ruta_video_final, fps=24)
        
        if clip_musica:
            clip_musica.close()
        video_final.close()

        # --- 5. SUBIDA AUTOMÁTICA A YOUTUBE SHORTS ---
        print("\n🚀 Iniciando subida automática a YouTube Shorts...")
        titulo_corto_youtube = f"Secretos de {personaje} que NO sabías 🤯 #Shorts"
        subir_a_youtube(ruta_video_final, titulo_corto_youtube, descripcion_yt)

        with open(ruta_historial, "a", encoding="utf-8") as f:
            f.write(f"- Personaje: {personaje} | Curiosidades contadas: {datos['resumen_curiosidades']}\n")
            
        print("\n📝 Historial local actualizado.")
    else:
        print("\n❌ No se pudo generar el vídeo completo.")

if __name__ == "__main__":
    asyncio.run(main())