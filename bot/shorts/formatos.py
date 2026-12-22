"""Construye cada tipo de vídeo con juegos y datos reales. Ninguna frase la escribe una IA.

Regla de la voz: nunca lee títulos de juegos (son en inglés y cambiaría el acento); salen en pantalla.
"""

import logging
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import combinations

from bot.config import rng
from bot.shorts import audio, clips, epic, steam
from bot.shorts.ajustes import ALTO, ANCHO, FAMILIA, ICONICOS, JUEGOS_LISTA, MEMORIA_JUEGOS, RONDAS
from bot.shorts.emojis import ACERTIJOS, CATEGORIAS, separar
from bot.shorts.escenas import Adivina, Cierre, Duelo, Emojis, Ficha, T_REVELAR

log = logging.getLogger(__name__)

MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()


@dataclass
class Guion:
    formato: str
    tema: str                  # nombre de la serie: "Adivina el juego"
    titulo: str
    descripcion: str
    escenas: list
    juegos: list               # claves de lo que sale, para no repetirlo
    textos: list               # resumen de cada escena para el historial
    tags: list = field(default_factory=list)
    tematica: str = "videojuegos"
    variantes: dict = field(default_factory=dict)
    episodio: int = 1


class SinMaterial(Exception):
    """No hay juegos o clips suficientes para este formato: se prueba con otro."""


@dataclass
class Contexto:
    videos: list               # historial
    carpeta: str
    con_voz: bool = True
    publicacion: datetime | None = None

    def usados(self, familia, memoria=MEMORIA_JUEGOS):
        recientes = [v for v in self.videos if FAMILIA.get(v.get("formato"), v.get("formato")) == familia][-memoria:]
        return {str(j) for v in recientes for j in v.get("juegos") or []}

    def ruta(self, nombre):
        return os.path.join(self.carpeta, nombre)


def fecha_corta(f=None):
    f = f or datetime.now(timezone.utc)
    return f"{f.day} {MESES[f.month - 1]} {f.year}"


def _unicos(juegos):
    """Quita los juegos de una saga que ya ha salido."""
    vistas, salida = set(), []
    for j in juegos:
        f = steam.franquicia(j.nombre)
        if f not in vistas:
            vistas.add(f)
            salida.append(j)
    return salida


def _muestra(lista, n):
    return rng.sample(lista, min(n, len(lista)))


def _primeros(funcion, candidatos, cuantos, hilos=5):
    """Prepara candidatos en paralelo hasta tener `cuantos` buenos (en el orden en que se pidieron)."""
    buenos, pendientes = [], list(candidatos)
    while pendientes and len(buenos) < cuantos:
        lote, pendientes = pendientes[:max(cuantos - len(buenos), 2) + 1], pendientes[max(cuantos - len(buenos), 2) + 1:]
        with ThreadPoolExecutor(hilos) as ex:
            tareas = {ex.submit(funcion, c): i for i, c in enumerate(lote)}
            hechos = {}
            for t in as_completed(tareas):
                try:
                    hechos[tareas[t]] = t.result()
                except Exception as e:
                    log.debug(f"Candidato descartado: {str(e)[:140]}")
        buenos += [hechos[i] for i in sorted(hechos) if hechos[i]]
    if len(buenos) < cuantos:
        raise SinMaterial(f"solo {len(buenos)} de {cuantos}")
    return buenos[:cuantos]


# ---- Adivina el juego ----
# (¿tiene que ser icónico?, reseñas mínimas, máximas)
NIVELES_ADIVINA = [(True, 250_000, 10**9), (True, 60_000, 400_000), (True, 25_000, 250_000), (False, 110_000, 10**9), (False, 60_000, 130_000)]
CIERRES_JUEGO = [("¿CUÁNTOS ACERTASTE?", "COMENTA TU PUNTUACIÓN", "¿Cuántos acertaste? Déjalo en los comentarios."),
                 ("¿LLEGASTE A 5?", "COMENTA CUÁNTOS SACASTE", "¿Llegaste a cinco? Dime cuántos sacaste."),
                 ("¿EN CUÁL FALLASTE?", "TE LEO EN COMENTARIOS", "¿En cuál fallaste? Te leo en los comentarios.")]
VOZ_RONDA = [["Nivel dos.", "Este también es fácil."], ["Ahora se complica.", "Vamos con el tres."],
             ["Este ya es difícil.", "Atento a este."], ["Y el último, para expertos.", "Último nivel, te deseo mucha suerte."]]


def _cierre(ctx, clip, titulo, resaltar=()):
    pregunta, llamada, frase = rng.choice(CIERRES_JUEGO)
    return Cierre(2.6, titulo, tuple(resaltar), [(0.1, frase)] if ctx.con_voz else [], clip=clip, pregunta=pregunta, llamada=llamada)


def adivina(ctx, modo):
    if not clips.ocr_disponible():   # sin lector de texto podría verse el título en el clip
        raise SinMaterial("no se puede comprobar que el título no salga en pantalla")
    usados = ctx.usados("adivina")
    conocidos = [j for j in _unicos(steam.juegos_conocidos()) if str(j.id) not in usados]
    duraciones = [3.6 + T_REVELAR] + [3.3 + T_REVELAR] * (RONDAS - 1)
    sorteo, repartidos = [], set()   # cada juego solo puede tocar en un nivel
    for iconico, minimo, maximo in NIVELES_ADIVINA:
        opciones = [j for j in conocidos if (j.id in ICONICOS) == iconico and minimo <= j.resenas < maximo and j.id not in repartidos]
        sorteo.append(rng.sample(opciones, min(7, len(opciones))))
        repartidos |= {j.id for j in sorteo[-1]}

    def ronda(n):
        for j in sorteo[n]:
            ficha = steam.ficha(j.id)
            if not ficha:
                continue
            nombre = steam.limpiar_nombre(ficha["name"])
            clip, foto = ctx.ruta(f"clip_{n}.mp4"), ctx.ruta(f"foto_{n}.jpg")
            if len(nombre) > 34 or (modo == "zoom" and not clips.captura(ficha, nombre, foto)):
                continue
            if clips.crear_clip(ficha, nombre, duraciones[n], ANCHO, ALTO, clip, ocultar_titulo=True):
                return j.id, nombre, clip, foto if modo == "zoom" else ""
        raise SinMaterial(f"nivel {n + 1} sin juegos con material")

    with ThreadPoolExecutor(RONDAS) as ex:
        rondas = list(ex.map(ronda, range(RONDAS)))
    nombres = tuple(r[1] for r in rondas)
    titulo, resaltar = rng.choice([("¿CUÁNTOS JUEGOS RECONOCES?", ("RECONOCES",)), ("ADIVINA EL JUEGO", ("JUEGO",)),
                                   ("¿QUÉ JUEGO ES?", ("JUEGO",))])
    inicio = {"¿CUÁNTOS JUEGOS RECONOCES?": "¿Cuántos juegos reconoces?", "ADIVINA EL JUEGO": "Adivina el juego.",
              "¿QUÉ JUEGO ES?": "¿Qué juego es?"}[titulo]
    escenas = []
    for n, (_, _, clip, foto) in enumerate(rondas):
        frase = inicio if n == 0 else rng.choice(VOZ_RONDA[n - 1])
        escenas.append(Adivina(duraciones[n], titulo, resaltar, [(0.05, frase)] if ctx.con_voz else [],
                               clip=clip, captura=foto, respuestas=nombres, n=n, modo=modo))
    escenas.append(_cierre(ctx, rondas[-1][2], titulo, ("5", "CUÁNTOS", "CUÁL")))
    gancho = {"pixel": ["¿Reconoces estos 5 juegos pixelados? 🎮", "5 juegos en píxeles: el último es para expertos 👾",
                        "Adivina el juego antes de que cargue ⏳"],
              "zoom": ["¿Qué juego es? Solo ves un trocito 🔍", "5 juegos con demasiado zoom: ¿los reconoces? 🔍",
                       "Adivina el juego con el zoom al máximo 🎮"]}[modo]
    return Guion(f"adivina_{modo}", "Adivina el juego", rng.choice(gancho),
                 "Cinco juegos, cinco niveles. ¿A cuántos llegas sin fallar?\n\nJuegos que salen: " + ", ".join(nombres),
                 escenas, [r[0] for r in rondas], [f"Nivel {n + 1}: {x}" for n, x in enumerate(nombres)],
                 ["adivina el juego", "quiz de videojuegos", "trivia gamer", *nombres])


# ---- Duelos ----
def _pareja(juegos, valor, regla, listos=()):
    """Dos juegos al azar que cumplan `regla(ganador, perdedor)`, o None. Mejor si ya tienen el clip hecho (`listos`)."""
    todas = list(combinations(juegos, 2))
    rng.shuffle(todas)
    todas.sort(key=lambda p: -sum(j.id in listos for j in p))
    for a, b in todas:
        if valor(a) != valor(b) and regla(*((a, b) if valor(a) > valor(b) else (b, a))):
            return a, b
    return None


def duelo(ctx, tipo):
    usados = ctx.usados("duelo", 12)
    conocidos = [j for j in _unicos(steam.juegos_conocidos()) if str(j.id) not in usados]
    if tipo == "jugadores":
        candidatos = _muestra([j for j in conocidos if j.jugadores > 2500 and (j.id in ICONICOS or j.resenas > 120_000)], 40)
        with ThreadPoolExecutor(8) as ex:
            for j, n in zip(candidatos, ex.map(lambda j: steam.jugadores_ahora(j.id), candidatos)):
                j.jugadores = n
        candidatos = [j for j in candidatos if j.jugadores > 1500]

        def valor(j):
            return j.jugadores

        def entre(a, b):
            return lambda g, p: a <= g.jugadores / p.jugadores <= b
        # la última es la sorpresa: gana el que tiene menos de la mitad de reseñas
        reglas = [entre(3, 12), entre(1.8, 4), entre(1.4, 2.5), lambda g, p: g.resenas < p.resenas / 2 and g.jugadores > 1.3 * p.jugadores]
        titulo, resaltar, sufijo = "¿CUÁL TIENE MÁS JUGADORES?", ("MÁS", "JUGADORES"), ""
        inicio, pie = "¿Cuál tiene más jugadores ahora mismo?", f"Jugadores a la vez en Steam · {fecha_corta()}"
        ganchos = ["¿Qué juego tiene MÁS jugadores? La última engaña 👀", "¿Cuál se juega más ahora mismo en Steam? 🎮",
                   "Duelo de juegos: ¿quién tiene más gente? 🔥"]
    else:
        candidatos = _muestra([j for j in conocidos if j.id in ICONICOS or j.resenas > 90_000], 60)

        def valor(j):
            return j.positivas

        def entre(a, b):
            return lambda g, p: a <= g.positivas - p.positivas <= b
        reglas = [entre(18, 45), entre(10, 20), entre(5, 10), lambda g, p: g.resenas < p.resenas / 3 and g.positivas - p.positivas >= 8]
        titulo, resaltar, sufijo = "¿CUÁL TIENE MEJOR NOTA?", ("MEJOR", "NOTA"), " %"
        inicio, pie = "¿Cuál tiene mejor nota de los jugadores?", f"Reseñas positivas en Steam · {fecha_corta()}"
        ganchos = ["¿Qué juego tiene MEJOR nota? Vas a discutir con la última 👀", "¿Cuál prefieren los jugadores? Duelo de notas ⭐",
                   "¿Mejor nota en Steam? No es el que crees ⭐"]
    rng.shuffle(candidatos)
    duraciones = [3.4 + T_REVELAR + 0.2] + [3.0 + T_REVELAR + 0.2] * 3

    maxima, preparados = max(duraciones), {}

    def lado(j):
        """Clip del juego (o None). Se guarda: si falla su rival, se vuelve a usar."""
        if j.id not in preparados:
            ficha, ruta = steam.ficha(j.id), ctx.ruta(f"clip_{j.id}.mp4")
            bueno = ficha and clips.crear_clip(ficha, j.nombre, maxima, ANCHO, ALTO // 2, ruta)
            if bueno:
                j.nombre = steam.limpiar_nombre(ficha["name"])
            preparados[j.id] = ruta if bueno else None
        return preparados[j.id]

    parejas = [None] * len(reglas)
    for _ in range(8):   # solo se buscan de nuevo las parejas en las que un juego no tiene tráiler que valga
        ocupados = {j.id for p in parejas if p for j in p}
        pendientes = []
        for n in [n for n, p in enumerate(parejas) if not p]:
            libres = [j for j in candidatos if j.id not in ocupados and preparados.get(j.id, "") is not None]
            nueva = _pareja(libres, valor, reglas[n], {i for i, ruta in preparados.items() if ruta})
            if not nueva:
                raise SinMaterial("no salen parejas igualadas")
            ocupados |= {j.id for j in nueva}
            pendientes.append((n, nueva))
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lado, [j for _, p in pendientes for j in p]))
        for n, p in pendientes:
            if all(preparados[j.id] for j in p):
                parejas[n] = p
        if all(parejas):
            break
    else:
        raise SinMaterial("demasiados juegos sin clips")
    escenas = []
    frases = [inicio, "¿Y cuál gana en esta ronda?", rng.choice(["Esta está más igualada.", "Piénsalo bien."]), rng.choice(["La última engaña.", "Y cuidado con esta."])]
    for n, (a, b) in enumerate(parejas):
        escenas.append(Duelo(duraciones[n], titulo, resaltar, [(0.05, frases[n])] if ctx.con_voz else [],
                             clips=(preparados[a.id], preparados[b.id]), nombres=(a.nombre, b.nombre), valores=(valor(a), valor(b)),
                             sufijo=sufijo, n=n, total=len(parejas), pie=pie))
    # el clip del cierre es vertical: se recorta de la última pareja
    fondo = ctx.ruta("clip_cierre.mp4")
    clips.a_vertical(preparados[parejas[-1][1].id], fondo)
    escenas.append(_cierre_duelo(ctx, fondo, titulo))
    nombres = [j.nombre for p in parejas for j in p]
    return Guion(f"duelo_{tipo}", "Duelo de juegos", rng.choice(ganchos),
                 f"Cuatro duelos con datos reales de Steam ({fecha_corta()}). ¿Cuántos acertaste?\n\nJuegos: " + ", ".join(nombres),
                 escenas, [j.id for p in parejas for j in p],
                 [f"{a.nombre} ({valor(a)}{sufijo}) vs {b.nombre} ({valor(b)}{sufijo})" for a, b in parejas],
                 ["duelo de juegos", "steam", "más o menos", *nombres])


def _cierre_duelo(ctx, clip, titulo):
    pregunta, llamada, frase = rng.choice([
        ("¿ACERTASTE LAS 4?", "COMENTA CUÁNTAS", "¿Acertaste las cuatro? Dímelo en los comentarios."),
        ("¿CUÁL TE SORPRENDIÓ?", "TE LEO EN COMENTARIOS", "¿Cuál te sorprendió más? Te leo.")])
    return Cierre(2.5, titulo, ("4", "SORPRENDIÓ"), [(0.1, frase)] if ctx.con_voz else [], clip=clip, pregunta=pregunta, llamada=llamada)


# ---- Emojis ----
def emojis(ctx):
    usados = ctx.usados("emojis", 18)
    libres = {c: [a for a in lista if f"{c}:{a[2]}" not in usados] for c, lista in ACERTIJOS.items()}
    # niveles 1, 2, 3, 4 y otro de 4
    validas = [c for c, l in libres.items() if all(sum(1 for a in l if a[0] == n) >= (2 if n == 4 else 1) for n in (1, 2, 3, 4))]
    if not validas:
        raise SinMaterial("acertijos agotados")
    ultima = next((v["juegos"][0].split(":")[0] for v in reversed(ctx.videos) if v.get("formato") == "emojis" and v.get("juegos")), None)
    categoria = rng.choice([c for c in validas if c != ultima] or validas)
    elegidos = [rng.choice([a for a in libres[categoria] if a[0] == n]) for n in (1, 2, 3)]
    elegidos += rng.sample([a for a in libres[categoria] if a[0] == 4], 2)
    singular, plural = CATEGORIAS[categoria]
    conocidos = [j for j in steam.juegos_conocidos(60_000) if j.positivas >= 85]

    def fondo(par):
        n, j = par
        ficha, ruta = steam.ficha(j.id), ctx.ruta(f"fondo_{n}.mp4")
        return ruta if ficha and clips.crear_clip(ficha, j.nombre, 5.2, ANCHO, ALTO, ruta) else None

    fondos = _primeros(fondo, list(enumerate(rng.sample(conocidos, 10))), 2)
    titulo, resaltar = f"ADIVINA {singular} CON EMOJIS", ("EMOJIS",)
    respuestas = tuple(a[2] for a in elegidos)
    escenas = []
    for n, (_, dibujos, _) in enumerate(elegidos):
        frase = f"Adivina {singular.lower()} con emojis." if n == 0 else rng.choice(VOZ_RONDA[n - 1])
        escenas.append(Emojis(3.4 + T_REVELAR, titulo, resaltar, [(0.05, frase)] if ctx.con_voz else [], clip=fondos[n % 2],
                              emojis=tuple(separar(dibujos)), respuestas=respuestas, n=n))
    escenas.append(_cierre(ctx, fondos[0], titulo, ("5", "CUÁNTOS", "CUÁL")))
    ganchos = [f"Adivina {singular.lower()} con emojis: ¿llegas a 5? 🤔", f"5 {plural} en emojis: la última es para expertos 🔥",
               f"¿Cuántas de estas 5 sacas solo con emojis? ({plural}) 🧩"]
    return Guion("emojis", "Adivina con emojis", rng.choice(ganchos),
                 f"Cinco acertijos de {plural} con emojis, del más fácil al más difícil.",
                 escenas, [f"{categoria}:{r}" for r in respuestas], [f"{a[1]} = {a[2]}" for a in elegidos],
                 ["adivina con emojis", f"adivina {singular.lower()}", plural, "quiz friki"],
                 tematica="videojuegos" if categoria == "videojuego" else "frikadas")


# ---- Listas ----
def precio_hablado(p):
    if not p:
        return "gratis"
    dolares, centavos = int(p), round((p - int(p)) * 100)
    if dolares == 0:
        return f"{centavos} centavos de dólar"
    return f"{dolares} {'dólar' if dolares == 1 else 'dólares'}" + (f" con {centavos}" if centavos else "")


_GENEROS_VACIOS = {"indie", "casual", "acceso anticipado", "free to play", "gratuitos", "gratis"}


def _generos(ficha):
    g = [x["description"].lower() for x in ficha.get("genres") or [] if x.get("description")]
    return [{"simuladores": "simulación", "multijugador masivo": "rol en línea"}.get(x, x) for x in g if x not in _GENEROS_VACIOS][:2]


def _ficha_escena(ctx, j, puesto, cabecera, resaltar, frase_dato, intro="", margen=0.0, **campos):
    """Escena de un juego: la duración la marca la voz. `margen`: segundos de clip de más para la entradilla."""
    ficha = steam.ficha(j.id)
    if not ficha:
        return None
    nombre = steam.limpiar_nombre(ficha["name"])
    generos = _generos(ficha)
    descripcion = steam.descripcion_es(ficha, nombre)
    if len(nombre) > 40 or not (descripcion or generos):
        return None
    que_es = descripcion or f"Un juego de {' y '.join(generos)}."
    frase = " ".join(x for x in (intro, que_es, frase_dato) if x)
    dur_voz = len(audio.voces([frase], _carpeta(ctx, f"voz_{j.id}"))[frase]) / audio.FREC
    duracion = max(5.5, dur_voz + 0.45)
    clip = ctx.ruta(f"clip_{j.id}.mp4")
    if duracion > 14 or not clips.crear_clip(ficha, nombre, duracion + margen, ANCHO, ALTO, clip):
        return None
    datos = tuple(x for x in (f"{j.positivas} % POSITIVAS" if j.positivas else "", *campos.pop("datos", ())) if x)
    return Ficha(duracion, cabecera, resaltar, [(0.05, frase)], clip=clip, nombre=nombre, puesto=puesto,
                 descripcion=que_es, datos=datos, **campos), j


def _carpeta(ctx, nombre):
    ruta = ctx.ruta(nombre)
    os.makedirs(ruta, exist_ok=True)
    return ruta


ORDEN = ["El primero.", "El segundo.", "Y el tercero."]


def _lista(ctx, formato, tema, juegos, cabecera, resaltar, inicio, ganchos, descripcion, tags, dato):
    """`dato(j)` -> (frase para la voz, campos de la ficha)."""
    if len(juegos) < JUEGOS_LISTA:
        raise SinMaterial(f"solo {len(juegos)} juegos")

    margen = max(_dur(ctx, frase) for frase in (inicio, *ORDEN)) + 0.1

    def preparar(j):
        frase, campos = dato(j)
        return _ficha_escena(ctx, j, 1, cabecera, resaltar, frase, "", margen, **campos)

    def con_descripcion(j):
        ficha = steam.ficha(j.id)
        return bool(ficha and steam.descripcion_es(ficha, steam.limpiar_nombre(ficha["name"])))

    juegos = juegos[:18]
    with ThreadPoolExecutor(6) as ex:   # delante, los que explican en español de qué van
        explicados = dict(zip((j.id for j in juegos), ex.map(con_descripcion, juegos)))
    juegos.sort(key=lambda j: not explicados[j.id])
    listos = _primeros(preparar, juegos, JUEGOS_LISTA)
    escenas = []
    for n, (e, j) in enumerate(listos):
        e.puesto = n + 1
        intro = inicio if n == 0 else ORDEN[n]
        entrada = _dur(ctx, intro) + 0.1
        e.voces = [(0.05, intro), (0.05 + entrada, e.voces[0][1])]
        e.duracion += entrada
        escenas.append(e)
    pregunta, llamada, frase = rng.choice([("¿CUÁL JUGARÍAS PRIMERO?", "COMENTA EL NÚMERO", "¿Cuál jugarías primero? Comenta el número."),
                                           ("¿YA JUGASTE ALGUNO?", "TE LEO EN COMENTARIOS", "¿Ya jugaste alguno? Te leo en los comentarios.")])
    escenas.append(Cierre(2.6, cabecera, ("PRIMERO", "ALGUNO"), [(0.1, frase)], clip=escenas[-1].clip, pregunta=pregunta, llamada=llamada))
    nombres = [e.nombre for e, _ in listos]
    return Guion(formato, tema, rng.choice(ganchos), f"{descripcion}\n\n" + "\n".join(f"{n}. {x}" for n, x in enumerate(nombres, 1)),
                 escenas, [j.id for _, j in listos], [f"{e.nombre}: {e.descripcion}" for e, _ in listos], [*tags, *nombres])


_duraciones = {}


def _dur(ctx, frase):
    if frase not in _duraciones:
        _duraciones[frase] = len(audio.voces([frase], _carpeta(ctx, "voz_intro"))[frase]) / audio.FREC
    return _duraciones[frase]


def _barajar_mejores(juegos, clave, n=24):
    mejores = sorted(juegos, key=clave, reverse=True)[:n]
    rng.shuffle(mejores)
    return mejores


def ofertas(ctx):
    usados = ctx.usados("lista")
    tope = rng.choice([5, 5, 10])
    juegos = [j for j in _unicos(steam.buscar(5, specials=1, filter="topsellers"))
              if j.precio and j.precio < tope and j.descuento >= 60 and j.positivas >= 85 and j.resenas >= 3000 and str(j.id) not in usados]
    cabecera = f"3 JUEGAZOS POR MENOS DE ${tope}"

    def dato(j):
        return (f"{j.positivas} por ciento de reseñas positivas, y está a {precio_hablado(j.precio)}.",
                {"etiqueta": f"-{j.descuento} %", "antes": f"${j.original:.2f}" if j.original else "", "precio": f"${j.precio:.2f}",
                 "pie": f"Precio en Steam (USD) · {fecha_corta()}"})
    return _lista(ctx, "ofertas", "Ofertas de Steam", _barajar_mejores(juegos, lambda j: j.resenas), cabecera, (f"${tope}",),
                  f"Tres juegazos por menos de {tope} dólares.",
                  [f"3 juegazos por menos de ${tope} en Steam 💸", f"Con ${tope} te llevas cualquiera de estos 3 🎮", f"Ofertas de Steam por menos de ${tope} que valen la pena 🔥"],
                  f"Ofertas vistas en Steam el {fecha_corta()} (precios en dólares; pueden cambiar según tu país y cuando acabe la promoción).",
                  ["ofertas de steam", "juegos baratos", "juegos baratos pc"], dato)


def gratis_siempre(ctx):
    usados = ctx.usados("lista")
    # los que más se juegan (suelen ser conocidos y con buen tráiler) y los mejor valorados
    todos = steam.buscar(4, maxprice="free", filter="topsellers") + steam.buscar(4, maxprice="free", sort_by="Reviews_DESC")
    juegos = [j for j in _unicos(todos)
              if j.precio == 0 and j.positivas >= 85 and j.resenas >= 5000 and str(j.id) not in usados]

    def dato(j):
        return f"{j.positivas} por ciento de reseñas positivas, y no cuesta nada.", {"etiqueta": "GRATIS", "pie": "Gratis en Steam"}
    return _lista(ctx, "gratis_siempre", "Juegos gratis", _barajar_mejores(juegos, lambda j: j.resenas, 40), "3 JUEGOS GRATIS QUE VALEN LA PENA", ("GRATIS",),
                  "Tres juegos gratis que valen la pena.",
                  ["3 juegos GRATIS que valen la pena 🎮", "Descarga gratis estos 3 juegos de Steam 🆓", "Sin pagar nada: 3 juegos gratis muy bien valorados ⭐"],
                  "Tres juegos gratuitos de Steam con muy buenas reseñas.", ["juegos gratis", "juegos gratis pc", "juegos gratis steam"], dato)


def pc_malo(ctx):
    usados = ctx.usados("lista")
    base = [j for j in _unicos(steam.juegos_conocidos()) if j.positivas >= 88 and str(j.id) not in usados][:260]
    rng.shuffle(base)
    ram = {}

    def vale(j):
        ficha = steam.ficha(j.id)
        ram[j.id] = steam.ram_minima(ficha) if ficha else None
        return j if ram[j.id] and ram[j.id] <= 4 else None
    juegos = _primeros(vale, base[:70], 9, hilos=6)

    def dato(j):
        gb = ram[j.id]
        cantidad = f"{gb:g} GB" if gb >= 1 else f"{gb * 1024:.0f} MB"
        hablado = f"{gb:g} {'giga' if gb == 1 else 'gigas'}" if gb >= 1 else f"{gb * 1024:.0f} megas"
        return (f"Pide solo {hablado} de RAM, y tiene un {j.positivas} por ciento de reseñas positivas.",
                {"etiqueta": f"{cantidad} DE RAM", "pie": "Requisitos mínimos según Steam"})
    return _lista(ctx, "pc_malo", "Juegos para PC malo", juegos, "3 JUEGAZOS PARA UN PC MALO", ("PC", "MALO"),
                  "Tres juegazos que piden muy poco PC.",
                  ["3 juegazos para un PC malo 💻", "¿PC de la abuela? Prueba estos 3 juegos 💻", "3 juegazos que piden 4 GB de RAM o menos 🔥"],
                  "Tres juegos muy bien valorados que piden 4 GB de RAM o menos en sus requisitos mínimos.",
                  ["juegos para pc malo", "juegos de pocos requisitos", "juegos pocos recursos", "juegos 4gb ram"], dato)


TEMAS_JOYAS = {"DE TERROR": 1667, "DE PUZLES": 1664, "DE SUPERVIVENCIA": 1662, "PARA JUGAR CON AMIGOS": 1685,
               "DE MUNDO ABIERTO": 1695, "METROIDVANIA": 1628, "EN PIXEL ART": 3964, "DE ESTRATEGIA": 9}


def joyas(ctx):
    usados = ctx.usados("lista")
    tema, etiqueta = rng.choice(list(TEMAS_JOYAS.items()))
    juegos = [j for j in _unicos(steam.buscar(5, tags=etiqueta, sort_by="Reviews_DESC", supportedlang="latam"))
              if j.positivas >= 92 and 600 <= j.resenas <= 9000 and j.precio is not None and str(j.id) not in usados]
    rng.shuffle(juegos)

    def dato(j):
        frase = f"Tiene un {j.positivas} por ciento de reseñas positivas."
        campos = {"precio": f"${j.precio:.2f}" if j.precio else "GRATIS", "pie": f"Datos de Steam · {fecha_corta()}"}
        if j.descuento:
            campos.update(etiqueta=f"-{j.descuento} %", antes=f"${j.original:.2f}" if j.original else "")
        return frase, campos
    return _lista(ctx, "joyas", "Joyas ocultas", juegos, f"3 JOYAS OCULTAS {tema}", ("JOYAS", "OCULTAS"),
                  f"Tres joyas ocultas {tema.lower()}.",
                  [f"3 joyas ocultas {tema.lower()} 💎", f"Juegos {tema.lower()} que se te pasaron 💎", f"Poca gente habla de estos 3 juegos {tema.lower()} 👀"],
                  f"Tres juegos {tema.lower()} con más del 90 % de reseñas positivas en Steam y poco conocidos.",
                  ["joyas ocultas", "juegos indie", f"juegos {tema.lower()}"], dato)


def regalo_pendiente(ctx):
    """El juego de pago gratis en Epic que aún no se ha contado y tiene ficha en Steam (de ahí sale el tráiler)."""
    contados = {str(x) for v in ctx.videos if v.get("formato") == "gratis_epic" for x in v.get("juegos") or []}
    try:
        for nombre, precio, fin in epic.regalos(ctx.publicacion):
            for j in steam.buscar(1, term=nombre)[:5]:
                if j.nombre.lower() == nombre.lower() and str(j.id) not in contados:
                    j.original = j.original or j.precio or precio
                    if j.original:   # si ya era gratis no es noticia
                        return j, fin
    except Exception as e:
        log.warning(f"No se pudieron mirar los regalos de Epic: {str(e)[:120]}")
    return None


def gratis_epic(ctx):
    regalo = regalo_pendiente(ctx)
    if not regalo:
        raise SinMaterial("no hay regalos nuevos")
    j, fin = regalo
    hasta = f"{fin.day} {MESES[fin.month - 1]}".upper()
    listo = _ficha_escena(ctx, j, 0, "ESTE JUEGO ESTÁ GRATIS", ("GRATIS",),
                          "Reclámalo en la tienda de Epic Games antes de que acabe, y es tuyo para siempre.",
                          f"Este juego de {precio_hablado(j.original)} ahora mismo está gratis.",
                          etiqueta="GRATIS", antes=f"${j.original:.2f}", datos=(f"HASTA EL {hasta}",), pie="En Epic Games Store")
    if not listo:
        raise SinMaterial("el regalo no tiene tráiler que valga")
    e, _ = listo
    cierre = Cierre(2.6, e.titulo, ("GRATIS",), [(0.1, "Compártelo con quien lo necesite.")], clip=e.clip, pregunta="¡CORRE, QUE SE ACABA!",
                    llamada=f"GRATIS HASTA EL {hasta}")
    return Guion("gratis_epic", "Gratis en Epic", f"{e.nombre} está GRATIS hasta el {hasta.lower()} 🎁",
                 f"{e.nombre} está gratis en Epic Games Store hasta el {hasta.lower()} (hora de fin: {fin:%H:%M} UTC). Precio habitual: ${j.original:.2f}.",
                 [e, cierre], [j.id], [f"{e.nombre}: gratis hasta el {hasta.lower()}"], ["juegos gratis", "epic games gratis", e.nombre])


CONSTRUCTORES = {
    "adivina_pixel": lambda c: adivina(c, "pixel"), "adivina_zoom": lambda c: adivina(c, "zoom"),
    "duelo_jugadores": lambda c: duelo(c, "jugadores"), "duelo_nota": lambda c: duelo(c, "nota"),
    "emojis": emojis, "ofertas": ofertas, "gratis_siempre": gratis_siempre, "pc_malo": pc_malo, "joyas": joyas,
    "gratis_epic": gratis_epic,
}
