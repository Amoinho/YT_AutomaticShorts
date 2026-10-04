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
from PIL import Image, ImageDraw, ImageFont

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
# 1. CONFIGURACIÓN DEL CEREBRO (GROQ)
# ============================================================

GROQ_API_KEY = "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"

client = Groq(
    api_key=GROQ_API_KEY
)

MODELO_ELEGIDO = "openai/gpt-oss-120b"


# ============================================================
# CREAR CARPETAS SI NO EXISTEN
# ============================================================

os.makedirs("historial", exist_ok=True)
os.makedirs("cache", exist_ok=True)
os.makedirs("video", exist_ok=True)


# ============================================================
# 2. MOTOR DE MÚSICA
# ============================================================

def obtener_musica_friki():

    busqueda = "epic superhero soundtrack"

    url_api = (
        "https://itunes.apple.com/search?"
        f"term={urllib.parse.quote(busqueda)}"
        "&media=music"
        "&entity=song"
        "&limit=30"
    )

    try:

        r = requests.get(
            url_api,
            timeout=10
        )

        datos = r.json()

        if datos.get("resultCount", 0) > 0:

            resultados = datos["results"]

            random.shuffle(resultados)

            for pista in resultados:

                if "previewUrl" in pista:

                    return pista["previewUrl"]

    except Exception as e:

        print(
            f"   [!] No se pudo obtener música: {e}"
        )

    return None


# ============================================================
# 3. SUBIDA A YOUTUBE
# ============================================================

def subir_a_youtube(
    ruta_video,
    titulo,
    descripcion
):

    try:

        import googleapiclient.discovery
        from googleapiclient.http import MediaFileUpload
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        import pickle

    except ImportError:

        print(
            "   [!] Faltan librerías. Ejecuta:"
            " pip install google-api-python-client "
            "google-auth-oauthlib"
        )

        return False


    print(
        "   [+] Conectando con la API de YouTube..."
    )


    SCOPES = [
        "https://www.googleapis.com/auth/youtube.upload"
    ]


    credentials = None


    if os.path.exists(
        "token_youtube.pickle"
    ):

        try:

            with open(
                "token_youtube.pickle",
                "rb"
            ) as token:

                credentials = pickle.load(
                    token
                )

        except Exception as e:

            print(
                f"   [!] No se pudo leer token_youtube.pickle: {e}"
            )

            credentials = None


    if not credentials or not credentials.valid:

        if (
            credentials
            and credentials.expired
            and credentials.refresh_token
        ):

            try:

                print(
                    "   [+] Renovando credenciales de YouTube..."
                )

                credentials.refresh(
                    Request()
                )

            except Exception as e:

                print(
                    f"   [!] No se pudieron renovar las credenciales: {e}"
                )

                return False

        else:

            if not os.path.exists(
                "client_secrets.json"
            ):

                print(
                    "   [!] ERROR: Falta client_secrets.json"
                )

                return False


            try:

                flow = (
                    InstalledAppFlow
                    .from_client_secrets_file(
                        "client_secrets.json",
                        SCOPES
                    )
                )

                credentials = (
                    flow.run_local_server(
                        port=0
                    )
                )

            except Exception as e:

                print(
                    f"   [!] Error durante la autenticación de YouTube: {e}"
                )

                return False


        try:

            with open(
                "token_youtube.pickle",
                "wb"
            ) as token:

                pickle.dump(
                    credentials,
                    token
                )

        except Exception as e:

            print(
                f"   [!] No se pudo guardar el token: {e}"
            )


    try:

        youtube = (
            googleapiclient.discovery.build(
                "youtube",
                "v3",
                credentials=credentials
            )
        )

    except Exception as e:

        print(
            f"   [!] No se pudo conectar con YouTube: {e}"
        )

        return False


    print(
        "   [+] Subiendo archivo a YouTube Shorts..."
    )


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
            "🎉 ¡VÍDEO PUBLICADO EN YOUTUBE SHORTS!"
        )

        print(
            "   https://youtube.com/shorts/"
            f"{response['id']}"
        )

        return True


    except Exception as e:

        print(
            f"   [!] Error de la API de YouTube: {e}"
        )

        return False


# ============================================================
# 4. IMÁGENES
# ============================================================

def adaptar_imagen_vertical(
    ruta_imagen
):

    try:

        img = Image.open(
            ruta_imagen
        )

        if img.mode != "RGB":

            img = img.convert(
                "RGB"
            )


        target_ratio = 720 / 1280

        w, h = img.size

        if w <= 0 or h <= 0:

            return False


        img_ratio = w / h


        if img_ratio > target_ratio:

            new_w = int(
                target_ratio * h
            )

            offset = (
                w - new_w
            ) // 2

            img = img.crop(
                (
                    offset,
                    0,
                    offset + new_w,
                    h
                )
            )

        else:

            new_h = int(
                w / target_ratio
            )

            offset = (
                h - new_h
            ) // 2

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


        img.save(
            ruta_imagen,
            "JPEG",
            quality=95
        )


        return True


    except Exception:

        return False


def imagen_valida(
    ruta_imagen
):

    try:

        with Image.open(
            ruta_imagen
        ) as img:

            img.verify()

        return True

    except Exception:

        return False


def obtener_hash_imagen(
    ruta_imagen
):

    try:

        img = Image.open(
            ruta_imagen
        ).convert(
            "RGB"
        )

        img = img.resize(
            (64, 64),
            Image.Resampling.LANCZOS
        )

        return hashlib.sha256(
            img.tobytes()
        ).hexdigest()

    except Exception:

        return None


# ============================================================
# 5. SUBTÍTULOS
# ============================================================

def obtener_fuentes_subtitulo():

    return [

        "impact.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",

        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",

        "C:/Windows/Fonts/impact.ttf",

        "C:/Windows/Fonts/Arialbd.ttf"
    ]


def cargar_fuente_subtitulo(
    texto,
    max_width=660
):

    imagen_prueba = Image.new(
        "RGB",
        (720, 200)
    )

    draw = ImageDraw.Draw(
        imagen_prueba
    )


    for ruta in obtener_fuentes_subtitulo():

        if not os.path.exists(ruta):

            continue

        for tamano in range(
            76,
            43,
            -2
        ):

            try:

                font = ImageFont.truetype(
                    ruta,
                    tamano
                )

                bbox = draw.textbbox(
                    (0, 0),
                    texto,
                    font=font,
                    stroke_width=4
                )

                ancho = (
                    bbox[2]
                    - bbox[0]
                )


                if ancho <= max_width:

                    return font

            except Exception:

                continue


    # Último recurso.
    return ImageFont.load_default()


def crear_imagen_subtitulo(
    texto,
    indice
):

    img = Image.new(
        "RGBA",
        (720, 400),
        (0, 0, 0, 0)
    )


    draw = ImageDraw.Draw(
        img
    )


    # Tres palabras aproximadamente,
    # pero con líneas mucho más grandes.
    lineas = textwrap.wrap(
        texto,
        width=18
    )


    if not lineas:

        lineas = [texto]


    # Utilizamos la misma fuente
    # para todas las líneas.
    texto_mas_largo = max(
        lineas,
        key=len
    )


    font = cargar_fuente_subtitulo(
        texto_mas_largo,
        max_width=660
    )


    alturas = []


    for linea in lineas:

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font,
            stroke_width=4
        )

        alturas.append(
            bbox[3] - bbox[1]
        )


    alto_total = (
        sum(alturas)
        + ((len(lineas) - 1) * 14)
    )


    y = (
        400 - alto_total
    ) / 2


    for linea, altura in zip(
        lineas,
        alturas
    ):

        bbox = draw.textbbox(
            (0, 0),
            linea,
            font=font,
            stroke_width=4
        )

        ancho = (
            bbox[2]
            - bbox[0]
        )


        x = (
            720 - ancho
        ) / 2


        draw.text(
            (x, y),
            linea,
            font=font,
            fill="#FFEA00",
            stroke_width=4,
            stroke_fill="black"
        )


        y += (
            altura
            + 14
        )


    ruta_sub = (
        f"cache/subtitulo_{indice}.png"
    )


    img.save(
        ruta_sub
    )


    return ruta_sub


# ============================================================
# 6. JSON Y VALIDACIÓN
# ============================================================

def extraer_json(
    texto
):

    try:

        texto_limpio = (
            texto
            .replace(
                "```json",
                ""
            )
            .replace(
                "```",
                ""
            )
            .strip()
        )


        return json.loads(
            texto_limpio
        )


    except Exception:

        match = re.search(
            r"\{.*\}",
            texto,
            re.DOTALL
        )


        if match:

            try:

                return json.loads(
                    match.group(0)
                )

            except Exception:

                pass


    return None


def validar_guion(
    datos
):

    if not isinstance(
        datos,
        dict
    ):

        return False


    escenas = datos.get(
        "escenas"
    )


    if not isinstance(
        escenas,
        list
    ):

        return False


    # EXACTAMENTE 7.
    if len(escenas) != 7:

        print(
            f"   [!] La IA devolvió "
            f"{len(escenas)} escenas en vez de 7."
        )

        return False


    campos_obligatorios = [
        "texto",
        "busqueda_internet",
        "prompt_emergencia"
    ]


    for numero, escena in enumerate(
        escenas,
        start=1
    ):

        if not isinstance(
            escena,
            dict
        ):

            print(
                f"   [!] La escena {numero} no es válida."
            )

            return False


        for campo in campos_obligatorios:

            valor = str(
                escena.get(
                    campo,
                    ""
                )
            ).strip()


            if not valor:

                print(
                    f"   [!] Falta '{campo}' "
                    f"en la escena {numero}."
                )

                return False


    return True


# ============================================================
# 7. MAIN
# ============================================================

async def main():

    print(
        "1. Revisando el historial friki..."
    )


    ruta_historial = (
        "historial/historial_friki.txt"
    )


    temas_usados = ""


    if os.path.exists(
        ruta_historial
    ):

        with open(
            ruta_historial,
            "r",
            encoding="utf-8"
        ) as f:

            temas_usados = f.read()


    if not temas_usados:

        temas_usados = (
            "Ninguno todavía. "
            "Elige cualquier personaje."
        )


    # ========================================================
    # PROMPT
    # ========================================================

    prompt = f"""

Eres un experto absoluto en Marvel, DC, cómics y cultura
friki. Tu trabajo es crear guiones para YouTube Shorts
verticales diseñados para conseguir una alta retención.

El objetivo no es simplemente contar datos.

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
- Crossovers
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
pregunta o revelación.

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

MUY IMPORTANTE:

DEBES DEVOLVER EXACTAMENTE 7 ESCENAS.

NI 6.
NI 8.
NI 9.

EXACTAMENTE 7.

ESCENA 1:
Hook inmediato.

ESCENA 2:
Primera curiosidad sorprendente.

ESCENA 3:
Curiosidad todavía más extraña o inesperada.

ESCENA 4:
Curiosidad oscura, profunda, perturbadora o relacionada
con continuidad/origen.

ESCENA 5:
Otro dato poco conocido.

ESCENA 6:
El dato más sorprendente del vídeo.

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

El título debe corresponder realmente al contenido.

NO utilices clickbait falso.

============================================================
DESCRIPCIÓN
============================================================

Crea una descripción breve para YouTube.

Debe explicar naturalmente el tema del Short.

Añade pocos hashtags relevantes.

Por ejemplo:

#Shorts
#Marvel
#DC
#Comics

============================================================
IMÁGENES
============================================================

Para cada escena proporciona una búsqueda de imágenes
en INGLÉS.

La búsqueda debe estar directamente relacionada con
la escena y el personaje.

NO utilices búsquedas genéricas repetidas para todas
las escenas.

Cada escena debe intentar representar visualmente
su propia curiosidad.

El prompt de emergencia también debe estar en INGLÉS.

Debe pedir:

- composición vertical
- escena específica
- pose diferente
- entorno diferente
- comic book art
- highly detailed

============================================================
FORMATO
============================================================

Devuelve ÚNICAMENTE un JSON válido.

NO escribas explicaciones antes o después.

EXACTAMENTE 7 elementos dentro de "escenas".

Utiliza exactamente esta estructura:

{{
  "personaje": "Nombre del personaje o tema",

  "titulo_youtube":
  "Título corto y atractivo para YouTube Shorts",

  "descripcion_youtube":
  "Descripción breve para YouTube con hashtags relevantes",

  "resumen_curiosidades":
  "Resumen muy breve de los 5 datos",

  "escenas": [
    {{
      "texto":
      "Texto de la voz en off en español.",

      "busqueda_internet":
      "3-6 palabras clave EN INGLÉS relacionadas con esta escena",

      "prompt_emergencia":
      "English description ONLY. Include the character or topic name. Specific scene, different pose and setting, comic book art style, highly detailed, vertical composition."
    }}
  ]
}}

RECUERDA:

"escenas" DEBE CONTENER EXACTAMENTE 7 ELEMENTOS.
"""


    # ========================================================
    # GENERACIÓN
    # ========================================================

    datos = None


    for intento in range(5):

        try:

            print(
                f"-> Generando guion con "
                f"{MODELO_ELEGIDO} "
                f"(Intento {intento + 1}/5)..."
            )


            chat_completion = (
                client
                .chat
                .completions
                .create(

                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],

                    model=MODELO_ELEGIDO,

                    temperature=0.8
                )
            )


            contenido = (
                chat_completion
                .choices[0]
                .message
                .content
            )


            datos = extraer_json(
                contenido
            )


            if validar_guion(
                datos
            ):

                print(
                    "   [+] Guion válido con exactamente 7 escenas."
                )

                break


            datos = None


        except Exception as e:

            print(
                f"   [!] Error en generación: {e}"
            )

            await asyncio.sleep(
                5
            )


    if not datos:

        print(
            "\n❌ Error crítico: "
            "La IA no consiguió generar "
            "un guion válido de 7 escenas."
        )

        return


    # ========================================================
    # DATOS DEL VÍDEO
    # ========================================================

    personaje = datos.get(
        "personaje",
        "Superheroe"
    )


    titulo_youtube = datos.get(
        "titulo_youtube",
        (
            f"El secreto de {personaje} "
            f"que casi nadie recuerda #Shorts"
        )
    )


    descripcion_youtube = datos.get(
        "descripcion_youtube",
        (
            f"Una curiosidad poco conocida "
            f"sobre {personaje}. "
            f"#Shorts #Marvel #DC #Comics"
        )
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


    # ========================================================
    # ASEGURAR LA ÚLTIMA ESCENA
    # ========================================================

    datos["escenas"][6][
        "busqueda_internet"
    ] = (
        f"{personaje} comic art "
        f"final portrait"
    )


    datos["escenas"][6][
        "prompt_emergencia"
    ] = (
        f"Epic final portrait of {personaje} "
        f"from comic books, different pose, "
        f"dramatic background, highly detailed, "
        f"vertical composition"
    )


    # ========================================================
    # PREPARACIÓN DEL VÍDEO
    # ========================================================

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()


    # ========================================================
    # CREACIÓN DE LAS 7 ESCENAS
    # ========================================================

    for i, escena in enumerate(
        datos["escenas"]
    ):

        print(
            f"\n--- Preparando escena {i + 1}/7 ---"
        )


        texto = str(
            escena["texto"]
        ).strip()


        archivo_audio = (
            f"cache/audio_{i}.mp3"
        )


        archivo_imagen = (
            f"cache/imagen_{i}.jpg"
        )


        # ====================================================
        # VOZ
        # ====================================================

        print(
            "Grabando voz..."
        )


        comunicador = edge_tts.Communicate(
            texto,
            "es-ES-AlvaroNeural",
            rate="+10%",
            pitch="+0Hz"
        )


        try:

            await comunicador.save(
                archivo_audio
            )

        except Exception as e:

            print(
                f"   [!] Error creando audio: {e}"
            )

            continue


        # ====================================================
        # IMAGEN
        # ====================================================

        imagen_descargada = False


        print(
            "Buscando arte para: "
            f"'{escena['busqueda_internet']}'..."
        )


        # ----------------------------------------------------
        # BUSCADOR
        # ----------------------------------------------------

        try:

            await asyncio.sleep(
                1
            )


            buscador = DDGS()


            resultados = list(
                buscador.images(
                    (
                        escena["busqueda_internet"]
                        + " comic art"
                    ),
                    max_results=20
                )
            )


            random.shuffle(
                resultados
            )


            for res in resultados:

                url_foto = (
                    res.get("image")
                )


                if not url_foto:

                    continue


                if (
                    url_foto
                    in urls_imagenes_usadas
                ):

                    continue


                url_lower = (
                    url_foto.lower()
                )


                if any(
                    palabra in url_lower
                    for palabra in [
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
                            "User-Agent": (
                                "Mozilla/5.0 "
                                "(Windows NT 10.0; Win64; x64) "
                                "AppleWebKit/537.36 "
                                "Chrome/131.0 Safari/537.36"
                            )
                        },

                        timeout=8
                    )


                    if (
                        r.status_code != 200
                        or len(r.content) < 5000
                    ):

                        continue


                    with open(
                        archivo_imagen,
                        "wb"
                    ) as f:

                        f.write(
                            r.content
                        )


                    if not imagen_valida(
                        archivo_imagen
                    ):

                        continue


                    if not adaptar_imagen_vertical(
                        archivo_imagen
                    ):

                        continue


                    hash_imagen = (
                        obtener_hash_imagen(
                            archivo_imagen
                        )
                    )


                    if not hash_imagen:

                        continue


                    # Evitar imagen repetida.
                    if (
                        hash_imagen
                        in hashes_imagenes_usadas
                    ):

                        print(
                            "   [!] Imagen repetida, "
                            "buscando otra..."
                        )

                        continue


                    hashes_imagenes_usadas.add(
                        hash_imagen
                    )


                    urls_imagenes_usadas.add(
                        url_foto
                    )


                    imagen_descargada = True


                    print(
                        "   [+] ¡Imagen única "
                        "encontrada y adaptada!"
                    )


                    break


                except Exception:

                    continue


        except Exception as e:

            print(
                "   [!] Error en búsqueda "
                f"de imágenes: {e}"
            )


        # ----------------------------------------------------
        # PLAN B: IA
        # ----------------------------------------------------

        if not imagen_descargada:

            print(
                "   [+] Plan B: "
                "Generando imagen con IA..."
            )


            for intento_imagen in range(
                5
            ):

                seed = random.randint(
                    1,
                    999999999
                )


                prompt_imagen = (
                    f"{escena['prompt_emergencia']}. "
                    f"Unique scene. "
                    f"Different composition from previous scenes. "
                    f"Distinct pose and environment. "
                    f"Variation seed {seed}."
                )


                url_img = (
                    "https://image.pollinations.ai/prompt/"
                    f"{urllib.parse.quote(prompt_imagen)}"
                    "?width=720"
                    "&height=1280"
                    "&nologo=true"
                    "&model=flux"
                    f"&seed={seed}"
                )


                try:

                    r = requests.get(
                        url_img,
                        timeout=30
                    )


                    if (
                        r.status_code != 200
                        or len(r.content) < 5000
                    ):

                        continue


                    with open(
                        archivo_imagen,
                        "wb"
                    ) as f:

                        f.write(
                            r.content
                        )


                    if not imagen_valida(
                        archivo_imagen
                    ):

                        continue


                    if not adaptar_imagen_vertical(
                        archivo_imagen
                    ):

                        continue


                    hash_imagen = (
                        obtener_hash_imagen(
                            archivo_imagen
                        )
                    )


                    if not hash_imagen:

                        continue


                    if (
                        hash_imagen
                        in hashes_imagenes_usadas
                    ):

                        continue


                    hashes_imagenes_usadas.add(
                        hash_imagen
                    )


                    imagen_descargada = True


                    print(
                        "   [+] ¡Arte IA único generado!"
                    )


                    break


                except Exception as e:

                    print(
                        "   [!] Error IA "
                        f"{intento_imagen + 1}/5: {e}"
                    )

                    await asyncio.sleep(
                        2
                    )


        # ----------------------------------------------------
        # SI NO HAY IMAGEN, LA ESCENA FALLA
        # ----------------------------------------------------

        if not imagen_descargada:

            print(
                f"   [!] No se pudo conseguir "
                f"una imagen para la escena {i + 1}."
            )

            continue


        # ====================================================
        # AUDIO
        # ====================================================

        try:

            clip_audio = AudioFileClip(
                archivo_audio
            )

        except Exception as e:

            print(
                f"   [!] Error abriendo audio: {e}"
            )

            continue


        duracion_total = (
            clip_audio.duration
        )


        if (
            not duracion_total
            or duracion_total <= 0
        ):

            clip_audio.close()

            print(
                "   [!] Audio sin duración válida."
            )

            continue


        # ====================================================
        # SUBTÍTULOS
        # ====================================================

        palabras = texto.split()


        chunks = [

            " ".join(
                palabras[j:j + 3]
            )

            for j in range(
                0,
                len(palabras),
                3
            )

        ]


        if not chunks:

            chunks = [
                texto
            ]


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


        for idx_c, chunk in enumerate(
            chunks
        ):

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


            ruta_sub = (
                crear_imagen_subtitulo(
                    chunk,
                    f"{i}_{idx_c}"
                )
            )


            clip_sub = (

                ImageClip(
                    ruta_sub
                )

                .with_duration(
                    duracion_chunk
                )

                .with_start(
                    tiempo_actual
                )

                .with_position(
                    ("center", 800)
                )

            )


            elementos_escena.append(
                clip_sub
            )


            tiempo_actual += (
                duracion_chunk
            )


        # ====================================================
        # ESCENA FINAL
        # ====================================================

        clip_escena = (

            CompositeVideoClip(
                elementos_escena,
                size=(720, 1280)
            )

            .with_duration(
                duracion_total
            )

            .with_audio(
                clip_audio
            )

        )


        clips_de_video.append(
            clip_escena
        )


        print(
            f"   [+] Escena {i + 1}/7 lista."
        )


    # ========================================================
    # COMPROBACIÓN CRÍTICA
    # ========================================================

    if len(clips_de_video) != 7:

        print(
            "\n❌ El vídeo no tiene las 7 escenas."
        )

        print(
            f"   Escenas válidas: "
            f"{len(clips_de_video)}/7"
        )

        print(
            "   No se publicará un vídeo incompleto."
        )

        return


    # ========================================================
    # ENSAMBLAJE
    # ========================================================

    print(
        "\n¡Ensamblando el vídeo final..."
    )


    video_final = concatenate_videoclips(
        clips_de_video,
        method="compose"
    )


    # ========================================================
    # MÚSICA
    # ========================================================

    print(
        "Buscando música épica de fondo..."
    )


    url_musica = (
        obtener_musica_friki()
    )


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


            if (
                r_musica.status_code == 200
                and len(r_musica.content) > 5000
            ):

                with open(
                    ruta_musica,
                    "wb"
                ) as f:

                    f.write(
                        r_musica.content
                    )


                if imagen_valida(
                    ruta_musica
                ):

                    # Esta comprobación no sirve para audio,
                    # por eso intentamos directamente abrirlo.
                    pass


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

                    from moviepy import (
                        concatenate_audioclips
                    )


                    clip_musica = (
                        concatenate_audioclips(
                            bloques
                        )
                    )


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


        except Exception as e:

            print(
                f"   [!] No se pudo añadir música: {e}"
            )


    # ========================================================
    # RENDER
    # ========================================================

    id_unico = random.randint(
        100,
        999
    )


    ruta_video_final = (
        os.path.abspath(
            "video/"
            f"Secretos_{titulo_limpio}_"
            f"{id_unico}.mp4"
        )
    )


    print(
        f"Renderizando {ruta_video_final} ..."
    )


    try:

        video_final.write_videofile(
            ruta_video_final,
            fps=24,
            codec="libx264",
            audio_codec="aac"
        )

    except Exception as e:

        print(
            f"\n❌ Error durante el render: {e}"
        )

        if clip_musica:

            try:
                clip_musica.close()
            except:
                pass

        try:
            video_final.close()
        except:
            pass

        return


    # ========================================================
    # CERRAR RECURSOS
    # ========================================================

    if clip_musica:

        try:
            clip_musica.close()
        except:
            pass


    try:

        video_final.close()

    except:

        pass


    for clip in clips_de_video:

        try:
            clip.close()
        except:
            pass


    # ========================================================
    # YOUTUBE
    # ========================================================

    print(
        "\n🚀 Iniciando subida automática "
        "a YouTube Shorts..."
    )


    youtube_ok = subir_a_youtube(
        ruta_video_final,
        titulo_youtube,
        descripcion_youtube
    )


    if not youtube_ok:

        print(
            "\n❌ El vídeo no se pudo publicar "
            "en YouTube."
        )

        print(
            "   El historial NO se marcará como completado."
        )

        return


    # ========================================================
    # HISTORIAL
    # ========================================================

    try:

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


    except Exception as e:

        print(
            f"   [!] No se pudo actualizar el historial: {e}"
        )


    print(
        "\n✅ PROCESO COMPLETADO."
    )


# ============================================================
# EJECUCIÓN
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )