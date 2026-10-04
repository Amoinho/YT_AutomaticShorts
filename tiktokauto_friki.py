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


# ============================================================
# 2. MÚSICA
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

        if datos.get(
            "resultCount",
            0
        ) > 0:

            resultados = datos[
                "results"
            ]

            random.shuffle(
                resultados
            )

            for pista in resultados:

                if "previewUrl" in pista:

                    return pista[
                        "previewUrl"
                    ]

    except Exception as e:

        print(
            f"   [!] Error buscando música: {e}"
        )

    return None


# ============================================================
# 3. YOUTUBE
# ============================================================

def subir_a_youtube(
    ruta_video,
    titulo,
    descripcion
):

    try:

        import googleapiclient.discovery

        from googleapiclient.http import (
            MediaFileUpload
        )

        from google_auth_oauthlib.flow import (
            InstalledAppFlow
        )

        from google.auth.transport.requests import (
            Request
        )

        import pickle

    except ImportError:

        print(
            "   [!] Faltan librerías de YouTube."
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
                f"   [!] Error leyendo token: {e}"
            )

            credentials = None


    if (
        not credentials
        or not credentials.valid
    ):

        if (
            credentials
            and credentials.expired
            and credentials.refresh_token
        ):

            try:

                print(
                    "   [+] Renovando credenciales..."
                )

                credentials.refresh(
                    Request()
                )

            except Exception as e:

                print(
                    f"   [!] Error renovando credenciales: {e}"
                )

                return False

        else:

            if not os.path.exists(
                "client_secrets.json"
            ):

                print(
                    "   [!] Falta client_secrets.json"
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
                    f"   [!] Error autenticando YouTube: {e}"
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
            f"   [!] Error conectando con YouTube: {e}"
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
            "\n🎉 ¡VÍDEO PUBLICADO EN YOUTUBE SHORTS!"
        )

        print(
            "https://youtube.com/shorts/"
            + response["id"]
        )

        return True


    except Exception as e:

        print(
            f"   [!] Error de YouTube: {e}"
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


        w, h = img.size

        if w <= 0 or h <= 0:

            return False


        target_ratio = 720 / 1280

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
# RELEVANCIA DE RESULTADOS
# ============================================================

def palabras_clave(
    texto
):

    texto = re.sub(
        r"[^a-zA-Z0-9áéíóúüñÁÉÍÓÚÜÑ ]",
        " ",
        texto
    )

    palabras = texto.lower().split()

    ignorar = {
        "the",
        "and",
        "for",
        "with",
        "from",
        "comic",
        "comics",
        "art",
        "panel",
        "image",
        "images",
        "character",
        "official",
        "book",
        "books",
        "marvel",
        "dc"
    }

    return [
        p
        for p in palabras
        if len(p) >= 3
        and p not in ignorar
    ]


def puntuacion_resultado(
    resultado,
    personaje,
    consulta
):

    texto = " ".join(
        str(resultado.get(campo, ""))
        for campo in [
            "title",
            "url",
            "source",
            "thumbnail",
            "image"
        ]
    ).lower()


    claves_personaje = palabras_clave(
        personaje
    )

    claves_consulta = palabras_clave(
        consulta
    )


    puntuacion = 0


    # El nombre del personaje pesa mucho.
    for palabra in claves_personaje:

        if palabra in texto:

            puntuacion += 8


    # Las palabras específicas de la escena
    # también pesan.
    for palabra in claves_consulta:

        if palabra in texto:

            puntuacion += 3


    # Penalizar resultados claramente genéricos.
    generico = [
        "wallpaper",
        "stock",
        "nature",
        "forest",
        "landscape",
        "background"
    ]


    for palabra in generico:

        if palabra in texto:

            puntuacion -= 3


    return puntuacion


# ============================================================
# 5. FUENTES PARA SUBTÍTULOS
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

        if not os.path.exists(
            ruta
        ):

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


    lineas = textwrap.wrap(
        texto,
        width=18
    )


    if not lineas:

        lineas = [
            texto
        ]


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
        + (
            (len(lineas) - 1)
            * 14
        )
    )


    y = (
        400
        - alto_total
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
            720
            - ancho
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
# 6. JSON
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


    if len(escenas) != 7:

        print(
            "   [!] La IA devolvió "
            f"{len(escenas)} escenas. "
            "Necesitamos exactamente 7."
        )

        return False


    campos = [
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

            return False


        for campo in campos:

            valor = str(
                escena.get(
                    campo,
                    ""
                )
            ).strip()


            if not valor:

                print(
                    f"   [!] Falta {campo} "
                    f"en escena {numero}."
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
            "Ninguno todavía."
        )


    # ========================================================
    # PROMPT
    # ========================================================

    prompt = f"""

Eres el guionista principal de un canal de YouTube Shorts
especializado en Marvel, DC, superhéroes, villanos, cómics
y cultura friki.

Tu objetivo es crear vídeos con potencial de alta retención.

No queremos simples listas de datos.

Queremos curiosidades que hagan pensar:

"¿Cómo no sabía esto?"

y que mantengan al espectador hasta el final.

============================================================
HISTORIAL
============================================================

Estos son los temas utilizados anteriormente:

{temas_usados}

NO repitas las mismas curiosidades ni el mismo enfoque.

============================================================
TEMÁTICAS
============================================================

Puedes utilizar:

Marvel
DC
Superhéroes
Villanos
Cómics
Orígenes
Versiones alternativas
Universos alternativos
Retcons
Continuidad
Crossovers
Rivalidades
Poderes
Debilidades
Personajes olvidados
Historias oscuras
Historias extrañas
Decisiones editoriales
Momentos perturbadores
Relaciones entre personajes
Datos ocultos de cómics
Detalles que las películas nunca explicaron

No te limites a los personajes más famosos.

Un personaje secundario puede ser mejor si tiene una
historia realmente sorprendente.

============================================================
RETENCIÓN
============================================================

La primera escena debe empezar directamente con el gancho.

NO digas:

"Hola."
"Hoy vamos a hablar de..."
"En este vídeo veremos..."

Empieza con una revelación, pregunta o afirmación
que despierte curiosidad.

Cada escena debe añadir información nueva.

No repitas conceptos.

El ritmo debe ser rápido.

Las frases deben funcionar perfectamente como voz en off.

La escena 6 debe contener uno de los datos más sorprendentes
del vídeo.

La escena 7 debe cerrar y provocar comentarios.

============================================================
CURIOSIDADES
============================================================

Utiliza información concreta y sorprendente.

Evita datos básicos conocidos por las películas.

Evita inventar información.

No presentes teorías de fans como hechos.

No inventes números de cómics, autores, poderes,
historias o acontecimientos.

============================================================
IMÁGENES
============================================================

ESTA PARTE ES MUY IMPORTANTE.

Cada escena tendrá una imagen diferente.

La búsqueda de cada escena DEBE representar visualmente
lo que se está diciendo.

La búsqueda DEBE incluir obligatoriamente el nombre exacto
del personaje o tema.

Por ejemplo, si el personaje es Abigail Arcane:

"Abigail Arcane Swamp Thing comic"

NO escribas simplemente:

"dark swamp comic"

Si la escena habla de un poder:

"Batman comic specific power"

Si habla de una versión alternativa:

"Spider-Man alternate universe comic"

La búsqueda debe contener:

1. Nombre del personaje.
2. Concepto concreto de la escena.
3. Contexto de cómic cuando corresponda.

NO utilices una búsqueda genérica para varias escenas.

============================================================
EXACTAMENTE 7 ESCENAS
============================================================

DEBES DEVOLVER EXACTAMENTE 7 ESCENAS.

Ni 6.
Ni 8.
Ni 9.

Exactamente 7.

Escena 1:
Hook.

Escena 2:
Primera curiosidad.

Escena 3:
Segunda curiosidad.

Escena 4:
Curiosidad oscura o profunda.

Escena 5:
Dato poco conocido.

Escena 6:
Dato más sorprendente.

Escena 7:
CTA breve.

NO enumeres las curiosidades.

No digas:

uno
dos
primero
segundo
primera curiosidad
segunda curiosidad

============================================================
TÍTULO
============================================================

Genera un título atractivo para YouTube Shorts.

Debe provocar curiosidad.

No utilices clickbait falso.

============================================================
DESCRIPCIÓN
============================================================

Descripción breve y natural.

Utiliza pocos hashtags relevantes.

============================================================
JSON
============================================================

Devuelve ÚNICAMENTE JSON válido.

Exactamente 7 elementos dentro de escenas.

Formato:

{{
  "personaje": "Nombre exacto del personaje o tema",

  "titulo_youtube":
  "Título corto y atractivo",

  "descripcion_youtube":
  "Descripción breve para YouTube",

  "resumen_curiosidades":
  "Resumen de las curiosidades",

  "escenas": [
    {{
      "texto":
      "Texto de voz en off.",

      "busqueda_internet":
      "NOMBRE DEL PERSONAJE + CONCEPTO ESPECÍFICO + COMIC",

      "prompt_emergencia":
      "English description of the exact scene with the character, specific action or subject, different composition, comic book art, highly detailed, vertical 9:16."
    }}
  ]
}}

RECUERDA:

- EXACTAMENTE 7 ESCENAS.
- El personaje DEBE aparecer en cada busqueda_internet.
- Cada búsqueda debe representar la escena.
- No uses búsquedas genéricas.
"""


    # ========================================================
    # GENERAR GUION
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
                    "   [+] Guion válido: "
                    "exactamente 7 escenas."
                )

                break


            datos = None


        except Exception as e:

            print(
                f"   [!] Error generando guion: {e}"
            )

            await asyncio.sleep(
                5
            )


    if not datos:

        print(
            "\n❌ No se pudo generar "
            "un guion válido."
        )

        return


    # ========================================================
    # DATOS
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
        f"\n¡Guion listo!"
    )

    print(
        f"Personaje: {personaje}"
    )

    print(
        f"Título: {titulo_youtube}"
    )


    # ========================================================
    # HASHES DE IMÁGENES
    # ========================================================

    clips_de_video = []

    hashes_imagenes_usadas = set()

    urls_imagenes_usadas = set()


    # ========================================================
    # 7 ESCENAS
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
                f"   [!] Error de voz: {e}"
            )

            continue


        # ====================================================
        # BÚSQUEDA DE IMAGEN
        # ====================================================

        imagen_descargada = False


        busqueda_original = str(
            escena[
                "busqueda_internet"
            ]
        ).strip()


        # FORZAMOS EL NOMBRE DEL PERSONAJE
        # aunque la IA se haya olvidado.
        consulta_imagen = (
            f'"{personaje}" '
            f'{busqueda_original} '
            f'comic character panel'
        )


        print(
            "Buscando imagen relacionada:"
        )

        print(
            f"   {consulta_imagen}"
        )


        try:

            await asyncio.sleep(
                1
            )


            buscador = DDGS()


            resultados = list(
                buscador.images(
                    consulta_imagen,
                    max_results=25
                )
            )


            # ------------------------------------------------
            # PUNTUAR RESULTADOS
            # ------------------------------------------------

            resultados_puntuados = []


            for resultado in resultados:

                puntuacion = (
                    puntuacion_resultado(
                        resultado,
                        personaje,
                        busqueda_original
                    )
                )


                resultados_puntuados.append(
                    (
                        puntuacion,
                        resultado
                    )
                )


            resultados_puntuados.sort(
                key=lambda x: x[0],
                reverse=True
            )


            print(
                f"   [+] Resultados encontrados: "
                f"{len(resultados_puntuados)}"
            )


            # ------------------------------------------------
            # PROBAR LOS MEJORES
            # ------------------------------------------------

            for puntuacion, res in (
                resultados_puntuados
            ):

                url_foto = res.get(
                    "image"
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


                # Evitar banners y basura.
                if any(
                    palabra in url_lower
                    for palabra in [
                        "advert",
                        "banner",
                        "doubleclick",
                        "pixel",
                        "tracking"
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

                        timeout=10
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


                    # Nunca reutilizar la misma imagen.
                    if (
                        hash_imagen
                        in hashes_imagenes_usadas
                    ):

                        continue


                    hashes_imagenes_usadas.add(
                        hash_imagen
                    )


                    urls_imagenes_usadas.add(
                        url_foto
                    )


                    imagen_descargada = True


                    print(
                        "   [+] Imagen encontrada."
                    )

                    print(
                        f"   [+] Relevancia: "
                        f"{puntuacion}"
                    )


                    break


                except Exception:

                    continue


        except Exception as e:

            print(
                f"   [!] Error buscando imágenes: {e}"
            )


        # ====================================================
        # PLAN B: IA
        # ====================================================

        if not imagen_descargada:

            print(
                "   [+] No se encontró una imagen "
                "adecuada."
            )

            print(
                "   [+] Generando imagen específica "
                "con IA..."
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
                    f"The main subject must clearly be "
                    f"{personaje}. "
                    f"Do not generate a generic landscape. "
                    f"Do not generate an empty environment. "
                    f"Show the character or the exact subject "
                    f"being discussed. "
                    f"Distinct scene and composition. "
                    f"Vertical 9:16. "
                    f"Seed {seed}."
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


                    if (
                        not hash_imagen
                        or hash_imagen
                        in hashes_imagenes_usadas
                    ):

                        continue


                    hashes_imagenes_usadas.add(
                        hash_imagen
                    )


                    imagen_descargada = True


                    print(
                        "   [+] Imagen específica "
                        "generada con IA."
                    )


                    break


                except Exception as e:

                    print(
                        f"   [!] IA "
                        f"{intento_imagen + 1}/5: {e}"
                    )

                    await asyncio.sleep(
                        2
                    )


        # ====================================================
        # SI NO HAY IMAGEN
        # ====================================================

        if not imagen_descargada:

            print(
                f"   ❌ No se pudo obtener "
                f"imagen para escena {i + 1}."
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
        # ESCENA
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
    # COMPROBAR LAS 7
    # ========================================================

    if len(
        clips_de_video
    ) != 7:

        print(
            "\n❌ NO SE PUBLICARÁ EL VÍDEO."
        )

        print(
            f"Solo se consiguieron "
            f"{len(clips_de_video)}/7 escenas."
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
                f"   [!] Error añadiendo música: {e}"
            )


    # ========================================================
    # RENDER
    # ========================================================

    id_unico = random.randint(
        100,
        999
    )


    ruta_video_final = os.path.abspath(
        "video/"
        f"Secretos_{titulo_limpio}_"
        f"{id_unico}.mp4"
    )


    print(
        f"Renderizando {ruta_video_final}..."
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
            f"❌ Error durante el render: {e}"
        )

        return


    # ========================================================
    # CERRAR
    # ========================================================

    try:

        if clip_musica:

            clip_musica.close()

    except:

        pass


    try:

        video_final.close()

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
            "\n❌ YouTube no confirmó "
            "la publicación."
        )

        print(
            "El historial NO se actualizará."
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
            f"   [!] Error actualizando historial: {e}"
        )


    print(
        "\n========================================"
    )

    print(
        "✅ PROCESO COMPLETADO"
    )

    print(
        "========================================"
    )


# ============================================================
# EJECUTAR
# ============================================================

if __name__ == "__main__":

    asyncio.run(
        main()
    )