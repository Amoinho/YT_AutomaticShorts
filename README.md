# BrucePingüin · Bot de YouTube Shorts

Bot que genera y publica automáticamente Shorts en español sobre cómics (Marvel, DC...) y videojuegos.
Publica 3 vídeos al día a hora fija (18:30, 23:00 y 02:30 UTC = 12:30, 17:00 y 20:30 en México) y aprende de las
visitas reales del canal qué temas y formatos funcionan.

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
         subida a YouTube programada a la siguiente hora libre + historial
```

## Estructura

```
TiktokBot/
├── main.py                  Punto de entrada (CLI): orquesta todo el flujo
├── bot/
│   ├── config.py            Configuración: claves, modelos, parámetros y rutas
│   ├── db.py                Conexión a PostgreSQL (Neon) y migraciones
│   ├── utils.py             Utilidades de texto genéricas
│   ├── historial.py         Historial de vídeos y estadísticas (en PostgreSQL)
│   ├── planificacion.py     Elección de tema, formato y variantes (A/B continuo)
│   ├── calendario.py        Horas de publicación: ¿hace falta un vídeo ahora?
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
│   ├── crear_mascota.py     Dibuja los PNG de la mascota
│   └── migrar_historial.py  Pasó el historial TXT/JSON a la base de datos
├── assets/                  fuentes/, mascota/, musica/, sfx/
├── credenciales/            client_secrets.json y token de YouTube
├── migraciones/             Esquema de la base de datos (SQL versionado)
├── historial/               Historial antiguo en TXT/JSON (ya migrado; solo de consulta)
├── docs/decisiones.md       Decisiones técnicas y los datos que las justifican
└── .github/workflows/       Ejecución programada en GitHub Actions
```

Los módulos dependen solo "hacia abajo": `config` y `catalogo` no importan nada del bot, y `main.py` es el único
que lo une todo.

## Uso

```bash
pip install -r requirements.txt

python main.py                         # genera un Short y lo programa en la siguiente hora libre
python main.py --ya                    # lo publica al momento
python main.py --no-subir              # genera el vídeo sin publicarlo (no toca el historial)
python main.py --solo-guion            # solo el guion (cache/ultimo_guion.json)
python main.py --guion F.json          # monta un guion ya generado (0 tokens)
python main.py --stats                 # muestra qué temas, formatos, variantes y tendencias funcionan
python main.py --tematica videojuegos  # fuerza la temática (comics o videojuegos)
python main.py -v                      # log detallado (imágenes, cortes, golpes...)
python main.py --tema "Batman" --formato versus --no-subir   # fuerza tema y/o formato (pruebas)
```

La primera vez hay que crear el token de YouTube con `python scripts/obtener_token.py` y subirlo al repositorio.
Los vídeos se guardan en `videos/` y los temporales en `cache/` (ninguno de los dos va a git).

## Publicación diaria

GitHub Actions retrasa los cron de 3 a 9 horas y a veces se salta alguno, así que la hora del cron no decide cuándo
sale el vídeo. El workflow se lanza cada 3 horas y `bot/calendario.py` mira si alguna hora de publicación de las
próximas 24 h está libre en el historial:

- Si hay hueco, genera el vídeo y lo sube **programado** a esa hora. YouTube lo publica puntual.
- Si no, termina en unos segundos sin instalar nada.

Si una ejecución falla o GitHub no la lanza, la siguiente cubre el hueco. Desde la pestaña *Actions* se puede lanzar
a mano con la opción «publicar ya».

## Base de datos

El historial de vídeos, sus estadísticas y la demanda de Wikipedia se guardan en PostgreSQL (Neon):

| Tabla | Contenido |
|---|---|
| `videos` | Un vídeo publicado: tema, formato, serie, variantes del test A/B (`JSONB`), hora de publicación... |
| `escenas` | El texto de cada escena, en orden |
| `estadisticas` | Última foto de cada vídeo: visitas, likes, enganche, retención |
| `visitas_diarias` | Serie temporal: las visitas de cada vídeo día a día |
| `estado` | Documentos JSON del bot (la demanda de Wikipedia) |

- El esquema está en `migraciones/` y `bot/db.py` aplica las migraciones pendientes al arrancar.
- Se usa la conexión directa (sin pooler): el bot hace pocas conexiones y cortas, y abre una por operación
  porque Neon suspende la base de datos tras 5 minutos sin uso (el render tarda más que eso).
- La URL se lee de `DATABASE_URL` (variable de entorno o `.env`) o, si no hay, de `credenciales/database_url.txt`.
- Guardar un vídeo es una transacción: se guardan el vídeo y todas sus escenas, o nada.
