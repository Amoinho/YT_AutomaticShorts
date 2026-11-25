# BrucePingüin · Bot de YouTube Shorts

Bot que genera y publica automáticamente Shorts en español sobre cómics (Marvel, DC...) y videojuegos.
Se ejecuta 3 veces al día en GitHub Actions y aprende de las visitas reales del canal qué temas y formatos funcionan.

## Flujo

```
historial + visitas del canal ─┐
tendencias de Wikipedia ───────┴─► planificación (tema, formato, variantes)
                                      │
                                      ▼
                         datos reales (artículo de Wikipedia)
                                      │
                                      ▼
                 guion con IA (Groq) ─► verificación de hechos y del gancho
                                      │
                                      ▼
          voz (Edge-TTS) + imágenes (Bing / IA) ─► montaje (MoviePy)
                                      │
                                      ▼
                   subida a YouTube + historial
```

## Estructura

```
TiktokBot/
├── main.py                  Punto de entrada (CLI): orquesta todo el flujo
├── bot/
│   ├── config.py            Configuración: claves, modelos, parámetros y rutas
│   ├── utils.py             Utilidades de texto genéricas
│   ├── historial.py         Historial de vídeos (TXT) y estadísticas (JSON)
│   ├── planificacion.py     Elección de tema, formato y variantes (A/B continuo)
│   ├── catalogo/            Datos estáticos
│   │   ├── personajes.py    Personajes de cómic, rivales y nicho
│   │   ├── juegos.py        Videojuegos y sus formatos
│   │   ├── formatos.py      Formatos de vídeo y series
│   │   └── consultas.py     Alias, nombre en español, universo, temática...
│   ├── investigacion/       Fuentes externas
│   │   ├── demanda.py       Tendencias (visitas de Wikipedia)
│   │   └── wikipedia.py     Contexto real para el guion
│   ├── guion/               Guion con IA
│   │   ├── prompts.py       Prompts y esquemas JSON
│   │   ├── llm.py           Cliente de Groq
│   │   ├── normalizacion.py Limpieza del guion
│   │   └── generador.py     Generación + verificación
│   ├── media/               Recursos del vídeo
│   │   ├── voz.py           TTS y tiempos de cada palabra
│   │   ├── imagenes.py      Búsqueda y tratamiento de imágenes
│   │   └── musica.py        Música y efectos de sonido
│   ├── video/               Composición
│   │   ├── tipografia.py    Fuentes y colores
│   │   ├── subtitulos.py    Subtítulos karaoke y rótulo
│   │   ├── efectos.py       Cámara, golpes, onomatopeyas
│   │   ├── mascota.py       Mascota animada
│   │   └── montaje.py       Montaje y render final
│   └── youtube/
│       ├── cliente.py       Credenciales, visitas y retención
│       └── subida.py        Subida y programación
├── scripts/
│   ├── obtener_token.py     Genera credenciales/token_youtube.pickle (una vez, en local)
│   └── crear_mascota.py     Dibuja los PNG de la mascota
├── assets/                  fuentes/, mascota/, musica/, sfx/
├── credenciales/            client_secrets.json y token de YouTube
├── historial/               Historial y estadísticas (los actualiza el workflow)
└── .github/workflows/       Ejecución programada en GitHub Actions
```

Los módulos dependen solo "hacia abajo": `config` y `catalogo` no importan nada del bot, y `main.py` es el único
que lo une todo.

## Uso

```bash
pip install -r requirements.txt

python main.py                         # genera un Short y lo publica en YouTube
python main.py --no-subir              # genera el vídeo sin publicarlo (no toca el historial)
python main.py --solo-guion            # solo el guion (cache/ultimo_guion.json)
python main.py --guion F.json          # monta un guion ya generado (0 tokens)
python main.py --stats                 # muestra qué temas, formatos, variantes y tendencias funcionan
python main.py --tematica videojuegos  # fuerza la temática (comics o videojuegos)
python main.py --tema "Batman" --formato versus --no-subir   # fuerza tema y/o formato (pruebas)
```

La primera vez hay que crear el token de YouTube con `python scripts/obtener_token.py` y subirlo al repositorio.
Los vídeos se guardan en `videos/` y los temporales en `cache/` (ninguno de los dos va a git).
