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

# --- CREAR CARPETAS SI NO EXISTEN ---
os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)

# --- MOTOR DE MÚSICA ---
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
    Eres un experto en cómics, Marvel, DC y cultura friki. Crea el guion para un vídeo de TikTok.
    HISTORIAL DE VÍDEOS YA HECHOS (NO repitas estas curiosidades):
    {temas_usados}
    
    El vídeo DEBE tener exactamente 7 escenas:
    1. Introducción: "5 Curiosidades que no sabías de [Personaje]"
    2. Curiosidad 1
    3. Curiosidad 2
    4. Curiosidad 3
    5. Curiosidad 4
    6. Curiosidad 5
    7. Despedida: "¡Comenta quién quieres que sea el siguiente y sígueme para más!"
    
    Devuelve ÚNICAMENTE un JSON con esta estructura exacta y nada de texto extra:
    {{
      "personaje": "Nombre del personaje",
      "descripcion_tiktok": "Título pegadizo para TikTok con hashtags (#marvel #dc #curiosidades)",
      "resumen_curiosidades": "Resumen muy breve de los 5 datos",
      "escenas": [
        {{
          "texto": "Frase que dirá la voz en off en español.",
          "busqueda_internet": "3-4 palabras clave EN INGLÉS incluyendo el personaje (ej: Spiderman comic art)",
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
                temperature=0.7,
            )
            datos = extraer_json(chat_completion.choices[0].message.content)
            if datos: break 
        except:
            await asyncio.sleep(5)
            
    if not datos:
        print("\n❌ Error crítico: La IA no pudo generar un formato correcto.")
        return
        
    personaje = datos.get("personaje", "Superheroe")
    descripcion_tiktok = datos.get("descripcion_tiktok", f"5 Curiosidades de {personaje} #parati #foryou #friki")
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
        try:
            await asyncio.sleep(2)
            buscador = DDGS()
            resultados = buscador.images(escena["busqueda_internet"] + " comic art", max_results=10)
            resultados_fiables = list(resultados)[2:] if len(resultados) > 2 else resultados
            
            for res in resultados_fiables:
                url_foto = res.get("image")
                if any(bad in url_foto.lower() for bad in ["news", "blog", "advert", "banner", "poster", "cinema"]):
                    continue
                try:
                    r = requests.get(url_foto, headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
                    if r.status_code == 200 and len(r.content) > 5000:
                        with open(archivo_imagen, "wb") as f: f.write(r.content)
                        if adaptar_imagen_a_tiktok(archivo_imagen):
                            imagen_descargada = True
                            print("   [+] ¡Imagen filtrada y adaptada correctamente!")
                            break
                except: continue 
        except: pass
            
        if not imagen_descargada:
            print("   [+] Plan B: Generando arte con IA...")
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
                    clip_musica = clip_musica.with_duration(duracion_video).with_volume_scaled(0.08)
                    video_final = video_final.with_audio(CompositeAudioClip([video_final.audio, clip_musica]))
            except: pass

        id_unico = random.randint(100, 999)
        ruta_video_final = os.path.abspath(f"video/Curiosidades_{titulo_limpio}_{id_unico}.mp4")
        
        print(f"Renderizando {ruta_video_final} ...")
        video_final.write_videofile(ruta_video_final, fps=24)
        
        if clip_musica:
            clip_musica.close()
        video_final.close()

        # --- 4. SUBIDA AUTOMÁTICA MEJORADA CON SELENIUM (ANTI-BLOQUEOS) ---
        print("\n🚀 Iniciando subida automática a TikTok con navegador...")
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            import time

            options = Options()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-gpu")
            options.add_argument("--window-size=1920,1080")
            options.add_argument("--headless=new")
            # Ocultar que es un navegador automatizado para evitar bloqueos
            options.add_argument("--disable-blink-features=AutomationControlled")
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option("useAutomationExtension", False)

            driver = webdriver.Chrome(options=options)
            
            # Cargar dominio base
            driver.get("https://www.tiktok.com")
            time.sleep(4)

            # Inyectar cookies
            cookie_file = "cookies_2.txt" if os.path.exists("cookies_2.txt") else "cookies.txt"
            if os.path.exists(cookie_file):
                with open(cookie_file, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("#") or not line.strip():
                            continue
                        parts = line.strip().split("\t")
                        if len(parts) >= 7:
                            domain, path, secure, expiry, name, value = parts[0], parts[2], parts[3], parts[4], parts[5], parts[6]
                            cookie_dict = {
                                "name": name,
                                "value": value,
                                "domain": domain.lstrip('.'),
                                "path": path
                            }
                            try:
                                driver.add_cookie(cookie_dict)
                            except:
                                pass
                print("   [+] Cookies inyectadas correctamente en el navegador.")

            # Ir al creador de contenido y recargar sesión
            driver.get("https://www.tiktok.com/creator-center/upload?lang=es")
            time.sleep(8)

            # Subir archivo de vídeo mediante el input
            file_input = WebDriverWait(driver, 25).until(
                EC.presence_of_element_located((By.XPATH, '//input[@type="file"]'))
            )
            file_input.send_keys(ruta_video_final)
            print("   [+] Vídeo cargado. Esperando a que procese completamente en la plataforma...")
            time.sleep(20) # Damos tiempo suficiente a que cargue el vídeo en la nube

            # Escribir la descripción de TikTok si el campo de texto está disponible
            try:
                caja_texto = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH, '//div[@contenteditable="true" or @role="combobox"]'))
                )
                caja_texto.click()
                caja_texto.clear()
                caja_texto.send_keys(descripcion_tiktok)
                print("   [+] Descripción y hashtags añadidos.")
                time.sleep(3)
            except:
                print("   [!] No se pudo rellenar la descripción automáticamente, continuando con la publicación...")

            # Buscar y hacer clic en el botón de publicar de forma segura
            try:
                # Buscamos botones cuyo texto o estructura coincida con publicar
                botones = driver.find_elements(By.TAG_NAME, "button")
                publicado = False
                for btn in botones:
                    if "publicar" in btn.text.lower() or "post" in btn.text.lower():
                        driver.execute_script("arguments[0].click();", btn)
                        publicado = True
                        break
                
                if publicado:
                    print("🎉 ¡VÍDEO PUBLICADO EN TIKTOK CON ÉXITO!")
                else:
                    print("   [!] El vídeo se ha subido al panel, revisa si falta un clic manual de confirmación.")
                
                time.sleep(10)
            except Exception as e:
                print(f"   [!] Aviso al pulsar el botón final: {e}")

            driver.quit()

        except Exception as e:
            print(f"   [!] Error crítico en la subida automática con Selenium: {e}")

        with open(ruta_historial, "a", encoding="utf-8") as f:
            f.write(f"- Personaje: {personaje} | Curiosidades contadas: {datos['resumen_curiosidades']}\n")
            
        print("\n📝 Historial actualizado.")
    else:
        print("\n❌ No se pudo generar el vídeo.")

if __name__ == "__main__":
    asyncio.main(main()) if hasattr(asyncio, 'main') else asyncio.run(main())
