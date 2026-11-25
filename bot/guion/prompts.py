# -*- coding: utf-8 -*-
"""Prompts y esquemas JSON del guionista y del verificador, y construcción del prompt de cada vídeo."""

from bot.catalogo.consultas import clave_personaje, info_formato, nombre_es, nombre_para_prompt, universo_de
from bot.catalogo.juegos import JUEGOS
from bot.config import NOMBRE_CANAL, TOTAL_ESCENAS
from bot.historial import edad_horas
from bot.utils import recortar, sin_asteriscos


# Instrucciones fijas (van en el mensaje de sistema). Un solo prompt para cómics y videojuegos.
# Lo que más cambió el resultado en las pruebas del 13-nov-2026:
#  · "cita": la IA copia primero la frase exacta de Wikipedia y luego escribe la escena. Sin eso rellenaba con inventos
#    ("descubrió que su sangre era venenosa"); con eso, las 6 escenas salieron con su frase comprobable.
#  · el gancho es el clímax contado por adelantado, no el principio de la historia, y se escriben 3 para elegir.
#  · nada de ficha técnica (números de cómic, fechas, premios): eran los vídeos que más se deslizaban.
PROMPT_SISTEMA = """Eres el guionista de {canal}, un canal de YouTube Shorts en español sobre cómics y videojuegos. Tu público es latinoamericano, de 16 a 35 años, ve el vídeo en el móvil y desliza en un segundo si no le interesa. Tu trabajo: que no deslice y que llegue al final.

ESCRIBES un guion de {n} escenas (frases para leer en voz alta) y de {pmin} a {pmax} palabras en total, hecho SOLO con hechos de los DATOS.

MÉTODO (en este orden):
1. Lee los DATOS y quédate con lo más extremo: muertes, traiciones, transformaciones, poderes absurdos, secretos, decisiones que lo cambiaron todo. No con lo primero que aparece.
2. Si UNA historia tiene al menos {min_hechos} hechos distintos, cuéntala entera. Si los DATOS son varias historias o datos cortos, haz un TOP con los 2 o 3 más fuertes, de menos a más ("y hay una versión todavía peor"). Nunca estires una historia corta con relleno ni con detalles que no estén en los DATOS.
3. Para cada escena copia primero en "cita" la frase EXACTA de los DATOS (en inglés, de 4 a 15 palabras seguidas, tal cual aparecen) que la demuestra, y después escribe "texto" contando solo lo que dice esa cita. Cada escena usa una cita distinta. Solo la última escena (la pregunta) puede llevar la cita vacía.

GANCHO (escena 1, de 7 a 13 palabras):
- NO es el principio de la historia: es su momento más fuerte (el clímax, el resultado o lo más raro), contado por adelantado. Después la escena 2 puede retroceder ("Todo empezó cuando…").
- Nombra al personaje o juego por su nombre famoso y suelta ya ese hecho, concreto: algo que haga pensar "¿¡qué!?" incluso a quien lo conoce bien.
- Funciona: un hecho que parece imposible o contradictorio ("Luigi saltaba más alto que Mario"), un choque entre dos nombres famosos ("Hulk se comió a Wolverine"), un duelo ("¿Quién gana: Batman o Wolverine?") o "Este es X, el villano capaz de [hazaña loca]".
- No funciona: lo que todo el mundo sabe ("Batman vio morir a sus padres"), premios, ventas o rankings ("ganó 39 premios"), promesas vagas ("el secreto que oculta", "lo que nadie sabe", "datos que no conocías"), fechas o números de cómic, ni empezar por "¿Sabías que", "Descubre", "Conoce", "Hoy" o "Imagina".
- En "ganchos_alternativos" escribe otras 2 formulaciones del MISMO hecho, con las mismas reglas.
{ejemplos}
DESARROLLO (escenas 2 a {pen}; cada una de 11 a 17 palabras, nunca menos de 10):
- Escena 2: sube la apuesta o abre una intriga ("Pero lo peor vino después"). Nada de contexto aburrido aquí.
- Cada escena cuenta un hecho NUEVO y concreto: qué pasó, quién lo hizo, cómo, qué consecuencia tuvo. Encadénalas con "pero", "así que", "hasta que", "el problema:", "y entonces", "y hay algo peor".
- Cuenta lo que PASA (trama, poderes, decisiones, secretos del juego o de su creación). Evita la ficha técnica: nada de números de cómic, fechas de publicación, guionistas, dibujantes, premios, notas ni ventas, salvo que eso sea justo lo sorprendente.
- El hecho más fuerte después del gancho va en la escena {pen}: es el premio por quedarse.

FINAL (escena {n}, de 8 a 14 palabras): un remate corto y una pregunta que se responda con UNA palabra eligiendo entre dos opciones concretas ("¿Batman o Wolverine?", "¿Héroe o villano?", "¿Lo perdonarías: sí o no?"). Escribe esas dos opciones, de 1 a 3 palabras cada una, en "opciones".

ESTILO: español latino neutro, como se lo contarías a un amigo: frases cortas, verbos de acción, cero relleno. Nada de "vosotros" ni palabras de España ("vale", "tío", "mola", "flipar", "guay") y nunca "coger". Prohibido: "icónico", "épico", "fascinante", "cabe mencionar", "sin lugar a dudas", "en resumen", emojis, numeraciones y paréntesis. Cifras siempre con dígitos. Los nombres de juegos y personajes, en su forma oficial. En cada escena marca 1 o 2 palabras clave así: *PALABRA* (una sola palabra entre asteriscos).

VERDAD (lo más importante): no inventes escenas, poderes, cifras, nombres ni resultados, no mezcles historias distintas como si fueran una, no exageres lo que dicen los DATOS ("se inspiró en" no es "robó") y copia los nombres propios tal cual. Un guion menos espectacular pero verdadero vale más que uno inventado: cada escena se comprueba contra su cita.

IMÁGENES: por escena, 3 búsquedas distintas para Bing Images en inglés (3 a 6 palabras) que muestren lo que se narra, con el nombre oficial en inglés de quien aparece. Ej.: "Venom eating Spider-Man comic", "Kratos Blades of Chaos God of War".

METADATOS:
- fuente: el cómic, saga, película o juego REAL en que se basa (con el año solo si sale en los DATOS). Decídelo antes de escribir.
- titulo_youtube: máximo 60 caracteres, concreto e intrigante, con el nombre del personaje o juego. Ej.: "El día que Wolverine mató a todos los X-Men", "Por qué Mario se llamaba Jumpman".
- titulo_pantalla: de 3 a 6 palabras en MAYÚSCULAS que resuman el gancho. Ej.: "WOLVERINE MATÓ A LOS X-MEN".
- descripcion_youtube: 1 o 2 frases con las palabras que la gente busca.
- resumen: máximo 20 palabras con los hechos concretos que cuentas."""

# Ganchos reales del canal con su enganche (% que no deslizó). Se usan mientras el historial tenga pocos datos;
# después ejemplos_ganchos() pone los mejores y los peores del propio historial, así el guion aprende solo.
GANCHOS_REFERENCIA = [
    (65, "¿Qué pasaría si Drax luchara contra Lobo, el cazarrecompensas más temible?"),
    (58, "Luigi fue el primer personaje que saltó más alto que Mario."),
    (56, "Este es Maggott, el mutante de Marvel capaz de devorar materia con sus babosas."),
    (55, "Pikachu nació de la mano de Atsuko Nishida, no de Ken Sugimori."),
    (32, "Batman vio a sus padres morir… y juró luchar contra el crimen."),
    (28, "Batman: Arkham Asylum arrasó en 2009 con premios que nadie esperaba."),
    (27, "Half-Life 2 se llevó 39 premios Juego del Año."),
    (17, "Link dejó su icónico verde en Breath of the Wild."),
]

# Orden pensado: primero la fuente real (ancla los hechos), luego cada escena con su cita ANTES del texto,
# y al final los ganchos alternativos y el título, cuando ya sabe qué historia cuenta.
ESQUEMA_GUION = {
    "type": "object",
    "properties": {
        "fuente": {"type": "string"},
        # Sin minItems/maxItems: Groq no los impone al generar, solo valida después y devuelve error 400
        # (= otra llamada pagada). El número de escenas e imágenes se ajusta en local en normalizar_guion().
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "cita": {"type": "string"},
                    "texto": {"type": "string"},
                    "imagenes": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["cita", "texto", "imagenes"],
                "additionalProperties": False,
            },
        },
        "ganchos_alternativos": {"type": "array", "items": {"type": "string"}},
        "opciones": {"type": "array", "items": {"type": "string"}},
        "titulo_youtube": {"type": "string"},
        "titulo_pantalla": {"type": "string"},
        "descripcion_youtube": {"type": "string"},
        "resumen": {"type": "string"},
    },
    "required": ["fuente", "escenas", "ganchos_alternativos", "opciones", "titulo_youtube", "titulo_pantalla",
                 "descripcion_youtube", "resumen"],
    "additionalProperties": False,
}


def ya_contado_sobre(videos, personaje, maximo=6):
    clave = clave_personaje(personaje)
    items = []
    for v in reversed(videos):
        if clave_personaje(v.get("personaje")) != clave:
            continue
        detalle = v.get("resumen") or " ".join((v.get("escenas") or [])[:2])
        titulo = sin_asteriscos(v.get("titulo"))
        if v.get("fuente"):
            titulo = f"{titulo} [{sin_asteriscos(v['fuente'])}]"
        linea = " — ".join(x for x in (titulo, sin_asteriscos(detalle)) if x)
        if linea:
            items.append(recortar(linea, 230))
        if len(items) >= maximo:
            break
    return items


def titulos_recientes(videos, excluir=None, maximo=8):
    clave = clave_personaje(excluir) if excluir else None
    resultado = []
    for v in reversed(videos):
        if clave and clave_personaje(v.get("personaje")) == clave:
            continue
        t = sin_asteriscos(v.get("titulo"))
        if t:
            resultado.append(recortar(t, 90))
        if len(resultado) >= maximo:
            break
    return resultado


def ejemplos_ganchos(videos, n=4):
    """Los ganchos del propio canal que más y que menos gente retuvieron, con su enganche real (% que no deslizó).
    Van en el prompt del guionista y en el del juez de ganchos: el canal aprende solo qué frases funcionan con SU
    público. Con pocos datos se usan los de GANCHOS_REFERENCIA."""
    reales = {}
    for v in videos:
        if (isinstance(v.get("enganche"), (int, float)) and v.get("escenas") and (v.get("views") or 0) >= 200
                and edad_horas(v) >= 48):
            reales[recortar(sin_asteriscos(v["escenas"][0]), 120)] = round(100 * v["enganche"])
    pares = sorted(((e, t) for t, e in reales.items()), reverse=True)
    if len(pares) < 16:
        pares = sorted(GANCHOS_REFERENCIA, reverse=True)
    return pares[:n] + pares[-n:]


def texto_ejemplos(videos):
    return "\n".join(f'  {e} %: "{t}"' for e, t in ejemplos_ganchos(videos))


def prompt_sistema(plan, videos):
    n = plan.get("n_escenas") or TOTAL_ESCENAS
    ejemplos = ("- Ganchos reales de este canal y el porcentaje de gente que NO deslizó (aprende de ellos):\n"
                + texto_ejemplos(videos) + "\n")
    return PROMPT_SISTEMA.format(canal=NOMBRE_CANAL, n=n, pen=n - 1, pmin=n * 12 - 6, pmax=n * 15,
                                 min_hechos=n - 2, ejemplos=ejemplos)


def construir_prompt_usuario(plan, videos, contexto):
    p = plan["personaje"]
    formato = info_formato(plan["formato"])
    nombre_corto = nombre_es(p)
    rival = nombre_es(plan["rival"]) if plan.get("rival") else ""
    partes = []
    if p in JUEGOS:
        partes.append(f"TEMA (videojuegos): {nombre_para_prompt(p)} — saga {JUEGOS[p][0]}")
    else:
        universo = universo_de(p)
        partes.append(f"PERSONAJE: {nombre_para_prompt(p)}" + (f" ({universo})" if universo else ""))
    if rival:
        partes.append(f"RIVAL: {nombre_para_prompt(plan['rival'])}")
    partes.append(f"FORMATO: {formato['nombre']}")
    partes.append("ENFOQUE: " + formato["guia"].format(p=nombre_corto, rival=rival or "su rival"))
    if plan.get("tendencia"):
        partes.append("ESTÁ DE MODA: mucha gente lo busca estos días. Si los DATOS explican por qué (un estreno, un "
                      "anuncio, un lanzamiento con su fecha), empieza por ahí; si no lo explican, no lo inventes.")
    if plan.get("secuela_de"):
        partes.append(f"ES LA PARTE {plan['parte']} de «{plan['secuela_de']}», que funcionó muy bien: mismo personaje y "
                      f"enfoque, pero otra historia u otros datos. titulo_youtube debe terminar en \"(Parte {plan['parte']})\".")
    ya = ya_contado_sobre(videos, p)
    if ya:
        partes.append(f"YA CONTADO SOBRE {nombre_corto.upper()} (no repitas estos hechos):\n" + "\n".join(f"- {x}" for x in ya))
    recientes = titulos_recientes(videos, excluir=p, maximo=6)
    if recientes:
        partes.append("ÚLTIMOS TÍTULOS DEL CANAL (no repitas su enfoque ni su estructura):\n" + "\n".join(f"- {t}" for t in recientes))
    partes.append("DATOS REALES (Wikipedia, en inglés). Elige de aquí lo más impactante y cuéntalo en español; todo lo "
                  "que afirmes tiene que estar aquí y cada escena lleva su cita copiada de aquí:\n<<<\n"
                  + contexto + "\n>>>")
    return "\n\n".join(partes)


PROMPT_VERIFICADOR = """Eres el verificador de datos y el editor de un canal de YouTube Shorts. Recibes unos DATOS (Wikipedia, en inglés), las ESCENAS de un guion en español (cada una con la CITA de los DATOS en la que dice basarse) y varios GANCHOS candidatos para abrir el vídeo.

1) ESCENAS. Para cada una decide si lo que afirma está en los DATOS (vale resumido, traducido o dicho con otras palabras).
- respaldada = false si afirma un hecho concreto (un suceso, una causa, un resultado, un objeto, un poder, un lugar, una fecha, una cifra o una persona) que no aparece en los DATOS, que los contradice, que mezcla dos historias distintas o que exagera lo que dicen (por ejemplo "robó" cuando los DATOS dicen "se inspiró en").
- respaldada = true si todo lo que afirma está en los DATOS, y también para lo que no es un hecho: opiniones, preguntas, remates, frases de transición ("pero lo peor vino después") y comparaciones en condicional ("ganaría", "podría") basadas en poderes o hazañas que sí están en los DATOS.
- motivo: máximo 12 palabras; si no está respaldada, di qué hecho es inventado.

2) GANCHOS. Para cada candidato:
- respaldado: el mismo criterio que para las escenas.
- nota de 1 a 10: cuánta gente dejaría de deslizar al oírlo en el primer segundo. Sube la nota si es un hecho concreto que sorprende incluso a un fan, se entiende al instante y nombra al personaje o juego por su nombre famoso. Bájala si es algo que todo el mundo sabe, si es vago o promete sin contar, si habla de premios, ventas, fechas o números de cómic, o si es largo o enrevesado.
Referencia real de este canal (gancho → porcentaje de gente que NO deslizó):
{ejemplos}"""

ESQUEMA_VERIFICACION = {
    "type": "object",
    "properties": {
        "escenas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"n": {"type": "integer"}, "respaldada": {"type": "boolean"}, "motivo": {"type": "string"}},
                "required": ["n", "respaldada", "motivo"],
                "additionalProperties": False,
            },
        },
        "ganchos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"n": {"type": "integer"}, "respaldado": {"type": "boolean"}, "nota": {"type": "integer"}},
                "required": ["n", "respaldado", "nota"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["escenas", "ganchos"],
    "additionalProperties": False,
}
