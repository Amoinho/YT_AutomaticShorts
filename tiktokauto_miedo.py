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

# Importaciones de Google, buscador y MoviePy
from google import genai
try:
    from ddgs import DDGS
except ImportError:
    from duckduckgo_search import DDGS

from moviepy import (
    ImageClip, AudioFileClip, concatenate_videoclips, 
    CompositeVideoClip, CompositeAudioClip
)

# --- 1. CONFIGURACIÓN ---
GEMINI_API_KEY = "AQ.Ab8RN6IemDa0dOMFHAzKFnhsA64DdvpBX_PD751mJ_5LaWc5qA"
client = genai.Client(api_key=GEMINI_API_KEY)

# --- CREAR CARPETAS SI NO EXISTEN ---
os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)

# --- MOTOR DE MÚSICA DE APPLE ---
def obtener_musica_segura(mood):
    terminos = {
        "terror": "horror movie score",
        "comedia": "funny silly background instrumental",
        "misterio": "mystery thriller score",
        "drama": "sad emotional piano soundtrack",
        "accion": "epic action movie score"
    }
    busqueda = terminos.get(mood, "cinematic background score")
    url_api = f"https://itunes.apple.com/search?term={urllib.parse.quote(busqueda)}&media=music&entity=song&limit=15"
    try:
        r = requests.get(url_api, timeout=10)
        datos = r.json()
        if datos.get("resultCount", 0) > 0:
            for pista in random.sample(datos["results"], min(15, datos["resultCount"])):
                if "previewUrl" in pista: return pista["previewUrl"]
    except:
        pass
    return None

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
        
    lineas = textwrap.wrap(texto, width=22)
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


async def main():
    print("1. Revisando el historial de vídeos antiguos...")
    
    # LEER EL HISTORIAL
    ruta_historial = "historial/historial.txt"
    temas_usados = ""
    if os.path.exists(ruta_historial):
        with open(ruta_historial, "r", encoding="utf-8") as f:
            temas_usados = f.read()
            
    if not temas_usados:
        temas_usados = "Ninguno todavía. Tienes total libertad."
    
    prompt = f"""
    Escribe una historia corta y atractiva para TikTok. (Puede ser de terror, curiosidades, misterio...).
    
    ¡MUY IMPORTANTE! NO repitas ninguna de estas historias que ya hemos hecho:
    {temas_usados}
    
    Devuelve ÚNICAMENTE un JSON con esta estructura exacta:
    {{
      "titulo": "titulo del video",
      "estado_de_animo": "ELIGE SOLO UNA: terror, comedia, misterio, drama, accion",
      "escenas": [
        {{
          "texto": "Frase del narrador en español. Atrapante y corta.",
          "busqueda_internet": "2 o 3 palabras clave EN INGLÉS para buscar fotos (ej: dark forest fog)",
          "prompt_emergencia": "English description ONLY. Safe for work. Highly realistic photo."
        }}
      ]
    }}
    Máximo 4 escenas.
    """
    
    contenido = ""
    for intento in range(5):
        try:
            print(f"-> Pensando nueva idea con Gemini (Intento {intento+1}/5)...")
            response = client.models.generate_content(
                model='gemini-3.8-flash',
                contents=prompt
            )
            contenido = response.text.replace("```json", "").replace("```", "").strip()
            break 
        except Exception as e:
            await asyncio.sleep(5)
            
    datos = json.loads(contenido)
    mood = datos.get("estado_de_animo", "misterio").lower()
    titulo_limpio = re.sub(r'[\\/*?:"<>|]', "", datos['titulo']) # Quita caracteres raros para el nombre del archivo
        
    print(f"\n¡Guion listo! Título: {datos['titulo']}")
    
    clips_de_video = [] 
    
    # --- 2. PROCESAR CADA ESCENA (GUARDANDO EN CACHE) ---
    for i, escena in enumerate(datos["escenas"]):
        print(f"\n--- Preparando escena {i+1} ---")
        texto = escena["texto"]
        
        # Guardamos los archivos temporales en la carpeta /cache
        archivo_audio = f"cache/audio_{i}.mp3"
        archivo_imagen = f"cache/imagen_{i}.jpg"
        
        print(f"Grabando voz...")
        comunicador = edge_tts.Communicate(texto, "es-ES-AlvaroNeural", rate="+0%", pitch="+0Hz")
        await comunicador.save(archivo_audio)
        
        imagen_descargada = False
        print(f"Buscando foto...")
        try:
            await asyncio.sleep(2)
            buscador = DDGS()
            resultados = buscador.images(escena["busqueda_internet"], max_results=3)
            for res in resultados:
                try:
                    r = requests.get(res.get("image"), headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
                    if r.status_code == 200:
                        with open(archivo_imagen, "wb") as f: f.write(r.content)
                        if adaptar_imagen_a_tiktok(archivo_imagen):
                            imagen_descargada = True
                            print("   [+] ¡Foto real adaptada!")
                            break
                except: continue 
        except: pass
            
        if not imagen_descargada:
            print("   [+] Plan B: Generando foto con IA...")
            url_img = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(escena['prompt_emergencia'])}?width=720&height=1280&nologo=true&model=flux"
            for _ in range(3):
                try:
                    r = requests.get(url_img, timeout=15)
                    if r.status_code == 200:
                        with open(archivo_imagen, "wb") as f: f.write(r.content)
                        imagen_descargada = True
                        break
                except: await asyncio.sleep(2)
        
        if not imagen_descargada: continue
            
        print("Dibujando subtítulos...")
        ruta_sub = crear_imagen_subtitulo(texto, i)
        
        clip_audio = AudioFileClip(archivo_audio)
        clip_imagen = ImageClip(archivo_imagen).with_duration(clip_audio.duration)
        clip_sub = ImageClip(ruta_sub).with_duration(clip_audio.duration).with_position(('center', 800))
        clip_escena = CompositeVideoClip([clip_imagen, clip_sub]).with_audio(clip_audio)
        clips_de_video.append(clip_escena)

    # --- 3. EXPORTAR VÍDEO FINAL ---
    if len(clips_de_video) > 0:
        print("\n¡Ensamblando el vídeo final...")
        video_final = concatenate_videoclips(clips_de_video, method="compose")
        
        url_musica = obtener_musica_segura(mood)
        ruta_musica = "cache/musica_fondo.mp3"
        if url_musica:
            try:
                r_musica = requests.get(url_musica, timeout=10)
                if r_musica.status_code == 200:
                    with open(ruta_musica, "wb") as f: f.write(r_musica.content)
                    clip_musica = AudioFileClip(ruta_musica)
                    duracion = min(clip_musica.duration, video_final.duration)
                    clip_musica = clip_musica.with_duration(duracion).with_volume_scaled(0.1)
                    video_final = video_final.with_audio(CompositeAudioClip([video_final.audio, clip_musica]))
            except: pass

        # GUARDAMOS EL VÍDEO EN LA CARPETA /video CON SU TÍTULO
        ruta_video_final = f"video/{titulo_limpio}.mp4"
        print(f"Renderizando {ruta_video_final} ...")
        video_final.write_videofile(ruta_video_final, fps=24)
        
        # ACTUALIZAMOS EL HISTORIAL
        with open(ruta_historial, "a", encoding="utf-8") as f:
            f.write(f"- {datos['titulo']}\n")
            
        print("\n✅ ¡VÍDEO TERMINADO Y GUARDADO EN LA CARPETA 'video'!")
        print("📝 Historial actualizado con éxito.")
    else:
        print("\n❌ No se pudo generar el vídeo.")

if __name__ == "__main__":
    asyncio.run(main())