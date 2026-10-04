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


# --- MOTOR DE MÚSICA DE APPLE ---

def obtener_musica_friki():
    busqueda = "epic superhero soundtrack"

    url_api = f"https://itunes.apple.com/search?term={urllib.parse.quote(busqueda)}&media=music&entity=song&limit=30"

    try:
        r = requests.get(url_api, timeout=10)
        datos = r.json()

        if datos.get("resultCount", 0) > 0:
            for pista in random.sample(
                datos["results"],
                min(30, datos["resultCount"])
            ):
                if "previewUrl" in pista:
                    return pista["previewUrl"]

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
        print(
            "   [!] Faltan librerías. Ejecuta: "
            "pip install google-api-python-client google-auth-oauthlib"
        )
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
                print(
                    "   [!] ERROR: Falta el archivo "
                    "'client_secrets.json' en la carpeta del bot."
                )
                return

            flow = InstalledAppFlow.from_client_secrets_file(
                "client_secrets.json",
                SCOPES
            )

            credentials = flow.run_local_server(port=0)

        with open("token_youtube.pickle", "wb") as token:
            pickle.dump(credentials, token)

    youtube = googleapiclient.discovery.build(
        "youtube",
        "v3",
        credentials=credentials
    )

    print("   [+] Subiendo archivo a YouTube Shorts...")

    try:

        request = youtube.videos().insert(
            part="snippet,status",

            body={
                "snippet": {
                    "title": titulo,

                    "description": (
                        descripcion
                        + "\n\n"
                        + "#Shorts #Marvel #DC #Comics #Curiosidades"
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

        print(
            f"🎉 ¡VÍDEO PUBLICADO EN YOUTUBE SHORTS! "
            f"Enlace: https://youtube.com/shorts/{response['id']}"
        )

    except Exception as e:
        print(f"   [!] Error de la API de YouTube: {e}")


# --- FUNCIONES DE IMAGEN ---

def adaptar_imagen_vertical(ruta_imagen):

    try:

        img = Image.open(ruta_imagen)

        if img.mode != 'RGB':
            img = img.convert('RGB')

        target_ratio = 720 / 1280

        w, h = img.size
        img_ratio = w / h

        if img_ratio > target_ratio:

            new_w = int(target_ratio * h)

            offset = (w - new_w) // 2

            img = img.crop(
                (
                    offset,
                    0,
                    offset + new_w,
                    h
                )
            )

        else:

            new_h = int(w / target_ratio)

            offset = (h - new_h) // 2

            img = img.crop(
                (
                    0,
                    offset,
                    w,
                    offset + new_h
                )
            )

        img = img.resize(
            (720, 1280),
            Image.Resampling.LANCZOS
        )

        img.save(ruta_imagen)

        return True

    except:
        return False


def crear_imagen_subtitulo(texto, indice):

    img = Image.new(
        'RGBA',
        (720, 400),
        (0, 0, 0, 0)
    )

    draw = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype(
            "impact.ttf",
            50
        )
    except:
        font = ImageFont.load_default()

    lineas = textwrap.wrap(
        texto,
        width=24
    )

    y = 10

    for linea in lineas:

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font
        )

        w = bbox[2] - bbox[0]

        x = (720 - w) / 2

        for adj_x in range(-3, 4):

            for adj_y in range(-3, 4):

                draw.text(
                    (
                        x + adj_x,
                        y + adj_y
                    ),
                    linea,
                    font=font,
                    fill="black"
                )

        draw.text(
            (x, y),
            linea,
            font=font,
            fill="#FFEA00"
        )

        y += (bbox[3] - bbox[1]) + 15

    ruta_sub = f"cache/subtitulo_{indice}.png"

    img.save(ruta_sub)

    return ruta_sub


def extraer_json(texto):

    try:

        texto_limpio = (
            texto
            .replace("```json", "")
            .replace("```", "")
            .strip()
        )

        return json.loads(texto_limpio)

    except:

        match = re.search(
            r'\{.*\}',
            texto,
            re.DOTALL
        )

        if match:

            try:
                return json.loads(match.group(0))

            except:
                pass

    return None


async def main():

    print("1. Revisando el historial friki...")

    ruta_historial = "historial/historial_friki.txt"

    temas_usados = ""

    if os.path.exists(ruta_historial):

        with open(
            ruta_historial,
            "r",
            encoding="utf-8"
        ) as f:

            temas_usados = f.read()

    if not temas_usados:

        temas_usados = (
            "Ninguno todavía. Elige cualquier personaje."
        )


    # ============================================================
    # PROMPT PRINCIPAL
    # ============================================================

    prompt = f"""

    Eres un experto absoluto en Marvel, DC, cómics y cultura
    friki. Tu trabajo es crear guiones para YouTube Shorts
    verticales diseñados para conseguir una alta retención.

    El objetivo NO es simplemente contar datos.

    El objetivo es conseguir que el espectador piense:

    "¿Cómo no sabía esto?"

    y quiera quedarse hasta el final.

    ============================================================
    HISTORIAL
    ============================================================

    Estos son vídeos/temas que ya hemos utilizado:

    {temas_usados}

    NO repitas las mismas curiosidades ni enfoques.

    ============================================================
    TEMÁTICAS DEL CANAL
    ============================================================

    El canal trata principalmente sobre:

    - Marvel
    - DC
    - Superhéroes
    - Villanos
    - Cómics
    - Historias extrañas de personajes
    - Versiones alternativas
    - Universos alternativos
    - Poderes y debilidades
    - Orígenes
    - Retcons
    - Continuidad
    - Momentos oscuros o perturbadores
    - Decisiones editoriales
    - Crossover
    - Rivalidades
    - Relaciones entre personajes
    - Personajes olvidados
    - Versiones extrañas de héroes y villanos
    - Datos frikis relacionados con cómics

    Puedes utilizar personajes muy famosos, pero también personajes
    secundarios o versiones poco conocidas cuando tengan una
    historia especialmente curiosa.

    NO hagas vídeos aburridos de datos básicos que todo el mundo
    conoce por las películas.

    ============================================================
    REGLAS DE RETENCIÓN
    ============================================================

    La primera escena debe enganchar inmediatamente.

    NO empieces con:

    "Hola"
    "Hoy vamos a hablar de..."
    "Aquí tienes cinco curiosidades..."

    Empieza directamente con una afirmación, misterio,
    pregunta o revelación que despierte curiosidad.

    Ejemplos de estructura:

    "Batman tuvo una versión tan extraña que casi parece otro personaje."

    "Lo que le ocurrió a este personaje en los cómics fue mucho
    más oscuro de lo que probablemente recuerdas."

    "Hay una versión de Spider-Man que casi nadie menciona."

    NO copies literalmente estos ejemplos. Úsalos únicamente
    como referencia de estilo.

    Cada escena debe aportar información NUEVA.

    No repitas la misma idea utilizando palabras diferentes.

    Mantén un ritmo rápido.

    Utiliza frases naturales para una voz en off.

    Evita párrafos largos y explicaciones innecesarias.

    Utiliza pequeños ganchos narrativos cuando tengan sentido:

    "Pero lo más extraño viene ahora..."

    "Y aquí es donde la historia se vuelve todavía más rara..."

    "Lo curioso es que..."

    "Pero hay un detalle que casi nadie recuerda..."

    No abuses de estas frases.

    ============================================================
    CALIDAD DE LAS CURIOSIDADES
    ============================================================

    Las curiosidades deben ser:

    - Sorprendentes.
    - Poco conocidas.
    - Concretas.
    - Fáciles de entender.
    - Interesantes incluso para alguien que no sea experto.
    - Basadas en hechos de los cómics o cultura relacionada.

    Evita inventar datos.

    Si no estás seguro de una curiosidad, utiliza otra.

    NO presentes rumores o teorías de fans como hechos.

    NO inventes números de cómic, autores, acontecimientos,
    poderes o historias.

    Prioriza datos concretos que puedan sorprender a un fan.

    ============================================================
    ESTRUCTURA EXACTA
    ============================================================

    El vídeo DEBE tener exactamente 7 escenas.

    ESCENA 1:
    Hook inmediato.

    Debe presentar el tema y crear una pregunta mental
    que el espectador quiera resolver.

    ESCENA 2:
    Primera curiosidad sorprendente.

    ESCENA 3:
    Curiosidad todavía más extraña o inesperada.

    ESCENA 4:
    Curiosidad oscura, profunda, perturbadora o relacionada
    con continuidad/origen.

    ESCENA 5:
    Otro dato poco conocido que cambie la percepción
    del personaje.

    ESCENA 6:
    El dato más sorprendente del vídeo.
    Debe funcionar como remate.

    ESCENA 7:
    CTA breve y natural:

    "¿Qué personaje debería aparecer después?
    Déjalo en comentarios y sígueme para más."

    NO enumeres las curiosidades.

    No digas:

    "uno"
    "dos"
    "primero"
    "segundo"
    "la primera curiosidad"
    "la segunda curiosidad"

    ============================================================
    TÍTULO DE YOUTUBE
    ============================================================

    Genera un título corto y atractivo.

    Debe crear curiosidad y misterio.

    Evita títulos genéricos como:

    "5 curiosidades sobre Batman"

    Prefiere estructuras como:

    "El secreto de Batman que casi nadie recuerda"

    "La versión de Spider-Man que Marvel quiso olvidar"

    "El detalle más extraño de este villano de DC"

    Son ejemplos de estilo, NO los copies.

    NO utilices clickbait falso.

    El título debe corresponder realmente al contenido.

    ============================================================
    DESCRIPCIÓN
    ============================================================

    Crea una descripción breve para YouTube.

    Debe explicar de forma natural el tema del Short.

    Añade pocos hashtags relevantes:

    #Shorts
    #Marvel
    #DC
    #Comics

    No llenes la descripción de hashtags.

    ============================================================
    IMÁGENES
    ============================================================

    Para cada escena proporciona una búsqueda de imágenes
    en INGLÉS.

    La búsqueda debe estar relacionada directamente con
    la escena y el personaje.

    Ejemplo:

    "Batman dark comic art"

    "Spider-Man alternate universe comic"

    "Doctor Doom classic comic art"

    El prompt de emergencia también debe estar en INGLÉS.

    ============================================================
    FORMATO
    ============================================================

    Devuelve ÚNICAMENTE un JSON válido.

    NO escribas explicaciones antes o después.

    Utiliza exactamente esta estructura:

    {{
      "personaje": "Nombre del personaje o tema",

      "titulo_youtube": "Título corto y atractivo para YouTube Shorts",

      "descripcion_youtube": "Descripción breve para YouTube con hashtags relevantes",

      "resumen_curiosidades": "Resumen muy breve de los 5 datos",

      "escenas": [
        {{
          "texto": "Texto de la voz en off en español.",

          "busqueda_internet": "3-6 palabras clave EN INGLÉS relacionadas con el personaje y la escena",

          "prompt_emergencia": "English description ONLY. Include the character or topic name. Comic book art style, highly detailed."
        }}
      ]
    }}

    """


    # ============================================================
    # GENERACIÓN DEL GUION
    # ============================================================

    datos = None

    for intento in range(5):

        try:

            print(
                f"-> Generando guion con {MODELO_ELEGIDO} "
                f"(Intento {intento+1}/5)..."
            )

            chat_completion = client.chat.completions.create(

                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],

                model=MODELO_ELEGIDO,

                temperature=0.8
            )

            datos = extraer_json(
                chat_completion
                .choices[0]
                .message
                .content
            )

            if datos:
                break

        except:

            await asyncio.sleep(5)


    if not datos:

        print(
            "\n❌ Error crítico: "
            "La IA no pudo generar un formato correcto."
        )

        return


    personaje = datos.get(
        "personaje",
        "Superheroe"
    )

    titulo_youtube = datos.get(
        "titulo_youtube",
        f"El secreto de {personaje} que casi nadie recuerda #Shorts"
    )

    descripcion_youtube = datos.get(
        "descripcion_youtube",
        f"Una curiosidad poco conocida sobre {personaje}. "
        f"#Shorts #Marvel #DC #Comics"
    )

    titulo_limpio = re.sub(
        r'[\\/*?:"<>|]',
        "",
        personaje
    ).replace(
        " ",
        "_"
    )


    print(
        f"\n¡Guion listo! Personaje: {personaje}"
    )

    print(
        f"🎬 Título: {titulo_youtube}"
    )


    # Nos aseguramos de que la última escena
    # tenga una imagen apropiada para el cierre.

    if len(datos["escenas"]) >= 7:

        datos["escenas"][6]["busqueda_internet"] = (
            f"{personaje} comic art wallpaper"
        )

        datos["escenas"][6]["prompt_emergencia"] = (
            f"Epic portrait of {personaje} "
            f"from comic books, highly detailed"
        )


    clips_de_video = []


    # ============================================================
    # CREACIÓN DE LAS 7 ESCENAS
    # ============================================================

    for i, escena in enumerate(datos["escenas"]):

        print(
            f"\n--- Preparando escena {i+1}/7 ---"
        )

        texto = escena["texto"]

        archivo_audio = (
            f"cache/audio_{i}.mp3"
        )

        archivo_imagen = (
            f"cache/imagen_{i}.jpg"
        )


        # --------------------------------------------------------
        # VOZ
        # --------------------------------------------------------

        print("Grabando voz...")

        comunicador = edge_tts.Communicate(
            texto,
            "es-ES-AlvaroNeural",
            rate="+10%",
            pitch="+0Hz"
        )

        await comunicador.save(
            archivo_audio
        )


        # --------------------------------------------------------
        # IMAGEN
        # --------------------------------------------------------

        imagen_descargada = False

        print(
            f"Buscando arte oficial en internet: "
            f"'{escena['busqueda_internet']}'..."
        )

        try:

            await asyncio.sleep(2)

            buscador = DDGS()

            resultados = buscador.images(
                escena["busqueda_internet"] + " comic art",
                max_results=10
            )

            resultados_fiables = (
                list(resultados)[2:]
                if len(resultados) > 2
                else resultados
            )


            for res in resultados_fiables:

                url_foto = res.get("image")

                if not url_foto:
                    continue

                if any(
                    bad in url_foto.lower()
                    for bad in [
                        "news",
                        "blog",
                        "advert",
                        "banner",
                        "poster",
                        "cinema"
                    ]
                ):
                    continue


                try:

                    r = requests.get(
                        url_foto,
                        headers={
                            "User-Agent": "Mozilla/5.0"
                        },
                        timeout=5
                    )

                    if (
                        r.status_code == 200
                        and len(r.content) > 5000
                    ):

                        with open(
                            archivo_imagen,
                            "wb"
                        ) as f:

                            f.write(r.content)


                        if adaptar_imagen_vertical(
                            archivo_imagen
                        ):

                            imagen_descargada = True

                            print(
                                "   [+] ¡Imagen filtrada "
                                "y adaptada correctamente!"
                            )

                            break

                except:

                    continue

        except:

            pass


        # --------------------------------------------------------
        # PLAN B: GENERACIÓN DE IMAGEN
        # --------------------------------------------------------

        if not imagen_descargada:

            print(
                "   [+] Plan B: Generando arte con IA..."
            )

            url_img = (
                "https://image.pollinations.ai/prompt/"
                f"{urllib.parse.quote(escena['prompt_emergencia'])}"
                "?width=720&height=1280&nologo=true&model=flux"
            )


            for _ in range(3):

                try:

                    r = requests.get(
                        url_img,
                        timeout=15
                    )

                    if r.status_code == 200:

                        with open(
                            archivo_imagen,
                            "wb"
                        ) as f:

                            f.write(r.content)

                        imagen_descargada = True

                        break

                except:

                    await asyncio.sleep(2)


        if not imagen_descargada:
            continue


        # ========================================================
        # SUBTÍTULOS DINÁMICOS
        # ========================================================

        clip_audio = AudioFileClip(
            archivo_audio
        )

        duracion_total = clip_audio.duration

        palabras = texto.split()

        chunks = [
            ' '.join(
                palabras[j:j+3]
            )
            for j in range(
                0,
                len(palabras),
                3
            )
        ]

        if not chunks:
            chunks = [texto]


        palabras_totales = max(
            len(palabras),
            1
        )


        elementos_escena = [
            ImageClip(
                archivo_imagen
            ).with_duration(
                duracion_total
            )
        ]


        tiempo_actual = 0


        for idx_c, chunk in enumerate(chunks):

            num_pal_chunk = len(
                chunk.split()
            )

            duracion_chunk = (
                duracion_total
                * (
                    num_pal_chunk
                    / palabras_totales
                )
            )


            ruta_sub = crear_imagen_subtitulo(
                chunk,
                f"{i}_{idx_c}"
            )


            clip_sub = (
                ImageClip(ruta_sub)
                .with_duration(
                    duracion_chunk
                )
                .with_start(
                    tiempo_actual
                )
                .with_position(
                    ('center', 800)
                )
            )


            elementos_escena.append(
                clip_sub
            )

            tiempo_actual += duracion_chunk


        clip_escena = (
            CompositeVideoClip(
                elementos_escena
            )
            .with_audio(
                clip_audio
            )
        )


        clips_de_video.append(
            clip_escena
        )


    # ============================================================
    # ENSAMBLAJE DEL VÍDEO
    # ============================================================

    if len(clips_de_video) > 0:

        print(
            "\n¡Ensamblando el vídeo final..."
        )

        video_final = concatenate_videoclips(
            clips_de_video,
            method="compose"
        )


        # --------------------------------------------------------
        # MÚSICA
        # --------------------------------------------------------

        print(
            "Buscando música épica de fondo..."
        )

        url_musica = obtener_musica_friki()

        ruta_musica = (
            "cache/musica_fondo.mp3"
        )

        clip_musica = None


        if url_musica:

            try:

                r_musica = requests.get(
                    url_musica,
                    timeout=10
                )

                if r_musica.status_code == 200:

                    with open(
                        ruta_musica,
                        "wb"
                    ) as f:

                        f.write(r_musica.content)


                    clip_musica = AudioFileClip(
                        ruta_musica
                    )


                    duracion_video = (
                        video_final.duration
                    )

                    bloques = []

                    duracion_acumulada = 0


                    while (
                        duracion_acumulada
                        < duracion_video
                    ):

                        bloques.append(
                            clip_musica
                        )

                        duracion_acumulada += (
                            clip_musica.duration
                        )


                    if len(bloques) > 1:

                        from moviepy import concatenate_audioclips

                        clip_musica = (
                            concatenate_audioclips(
                                bloques
                            )
                        )


                    # Música muy baja para que la voz
                    # siga siendo lo principal.

                    clip_musica = (
                        clip_musica
                        .with_duration(
                            duracion_video
                        )
                        .with_volume_scaled(
                            0.04
                        )
                    )


                    video_final = (
                        video_final
                        .with_audio(
                            CompositeAudioClip(
                                [
                                    video_final.audio,
                                    clip_musica
                                ]
                            )
                        )
                    )

            except:

                pass


        # --------------------------------------------------------
        # RENDER FINAL
        # --------------------------------------------------------

        id_unico = random.randint(
            100,
            999
        )


        ruta_video_final = os.path.abspath(
            f"video/Secretos_"
            f"{titulo_limpio}_"
            f"{id_unico}.mp4"
        )


        print(
            f"Renderizando {ruta_video_final} ..."
        )


        video_final.write_videofile(
            ruta_video_final,
            fps=24
        )


        if clip_musica:
            clip_musica.close()


        video_final.close()


        # ========================================================
        # SUBIDA AUTOMÁTICA A YOUTUBE SHORTS
        # ========================================================

        print(
            "\n🚀 Iniciando subida automática "
            "a YouTube Shorts..."
        )


        subir_a_youtube(
            ruta_video_final,
            titulo_youtube,
            descripcion_youtube
        )


        # ========================================================
        # HISTORIAL
        # ========================================================

        with open(
            ruta_historial,
            "a",
            encoding="utf-8"
        ) as f:

            f.write(
                f"- Personaje: {personaje} | "
                f"Curiosidades contadas: "
                f"{datos['resumen_curiosidades']}\n"
            )


        print(
            "\n📝 Historial actualizado."
        )


    else:

        print(
            "\n❌ No se pudo generar el vídeo."
        )


if __name__ == "__main__":
    asyncio.run(main())