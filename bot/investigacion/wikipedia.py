# -*- coding: utf-8 -*-
"""Datos reales de Wikipedia: el guion se basa en hechos, no en la memoria de la IA.

Localiza el artículo de cada tema y extrae los fragmentos relevantes para el formato elegido."""

import re
import time
from functools import lru_cache

import requests

from bot.catalogo.consultas import clave_personaje, nucleo_nombre, universo_de
from bot.catalogo.formatos import SECCIONES_FORMATO
from bot.catalogo.juegos import JUEGOS, PALABRAS_CIFRAS, SECCIONES_IGNORADAS_JUEGOS, SECCIONES_JUEGOS
from bot.catalogo.personajes import NICHO
from bot.config import rng
from bot.utils import normalizar_texto


WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_API_ES = "https://es.wikipedia.org/w/api.php"
# Wikipedia pide que los bots se identifiquen. Opcional: pon en WIKI_CONTACTO la URL de tu canal (menos bloqueos 429).
WIKI_CONTACTO = ""
WIKI_HEADERS = {"User-Agent": f"ShortsDivulgacionBot/1.0 ({WIKI_CONTACTO or 'Shorts sobre comics y videojuegos'}) python-requests"}
# Caracteres de Wikipedia por guion (~1.750 tokens). Antes 2.600 y un solo fragmento elegido al azar: la IA no podía
# escoger lo más impactante y, si ese trozo era flojo, rellenaba. Con 7.000 cabe en el límite de Groq
# (prompt ~3.800 + respuesta 2.800 < 8.000 tokens/minuto).
MAX_CONTEXTO = 7000


SECCIONES_IGNORADAS = ("see also", "references", "external links", "notes", "further reading", "bibliography",
                       "in other media", "reception", "collected editions", "footnotes", "citations")

# Identidades con varios portadores: el artículo genérico mezcla versiones (p. ej. hay un Nightwing kryptoniano)
WIKI_TITULOS = {
    "Nightwing": "Dick Grayson", "The Flash": "Barry Allen", "Green Lantern": "Hal Jordan",
    "Reverse-Flash": "Eobard Thawne", "Hawkeye": "Hawkeye (Clint Barton)",
    "Black Widow": "Black Widow (Natasha Romanova)", "Captain Marvel": "Carol Danvers",
    "Winter Soldier": "Bucky Barnes", "Supergirl": "Supergirl (Kara Zor-El)",
    "Ghost Rider": "Ghost Rider (Johnny Blaze)", "Red Hood": "Jason Todd",
    "Batman Who Laughs": "The Batman Who Laughs", "Ant-Man": "Ant-Man (Scott Lang)",
    "Spider-Gwen": "Spider-Woman (Gwen Stacy)", "Blue Beetle": "Blue Beetle (Jaime Reyes)",
    "Shazam": "Shazam (DC Comics)",
    "The Thing": "Thing (Marvel Comics)",  # "The Thing (character)" es el alien de la película de Carpenter
    # ampliación del 2026-11-13 (comprobados ese día)
    "Invincible": "Invincible (character)", "Spawn": "Spawn (character)", "Rorschach": "Rorschach (character)",
    "John Stewart": "John Stewart (character)", "Guy Gardner": "Guy Gardner (character)",
    "Black Cat": "Black Cat (Marvel Comics)", "Beast": "Beast (Marvel Comics)", "Iceman": "Iceman (Marvel Comics)",
    "Elektra": "Elektra (character)", "Iron Fist": "Iron Fist (character)", "Abomination": "Abomination (character)",
    "Maestro": "Maestro (character)", "Electro": "Electro (Marvel Comics)", "Vulture": "Vulture (Marvel Comics)",
    "Lizard": "Lizard (character)", "Batgirl": "Barbara Gordon", "Homelander": "Homelander",
    "Omni-Man": "Omni-Man", "Hellboy": "Hellboy", "Soldier Boy": "Soldier Boy", "Billy Butcher": "Billy Butcher",
    "Wonder Man": "Wonder Man", "Old Man Logan": "Old Man Logan", "Red Hulk": "Red Hulk",
    "Spider-Man 2099": "Spider-Man 2099", "Spider-Man Noir": "Spider-Man Noir",
}
PALABRAS_PELEA = ("fight", "fought", "battle", "defeat", "kill", "duel", "clash", "beat")
# Párrafos donde "pasan cosas": de ahí salen los guiones que la gente ve hasta el final (no de la ficha técnica)
PALABRAS_DRAMA = ("kill", "died", "death", "dead", "destroy", "murder", "betray", "secret", "reveal", "transform",
                  "resurrect", "sacrific", "corrupt", "possess", "infect", "zombie", "insane", "torture", "revenge",
                  "defeat", "devour", "enslave", "apocalyp", "accident", "cancel", "banned", "lawsuit", "glitch",
                  "hidden", "easter egg", "originally", "scrapped", "cut from", "prototype", "inspired", "rumor",
                  "controvers", "leak", "delay", "crunch", "record", "bankrupt", "stolen", "curse", "clone")


def _wiki(params, intentos=5, api=None):
    for intento in range(intentos):
        respuesta = requests.get(api or WIKI_API, params={"format": "json", "formatversion": 2, **params},
                                 headers=WIKI_HEADERS, timeout=20)
        if respuesta.status_code == 429 and intento < intentos - 1:  # Wikipedia limita ráfagas: esperar y repetir
            try:
                espera = float(respuesta.headers.get("Retry-After", ""))
            except ValueError:
                espera = 4.0 * (intento + 1)
            time.sleep(min(30.0, max(2.0, espera) + 1.0))  # lo que pide Wikipedia (ha llegado a pedir 27 s)
            continue
        respuesta.raise_for_status()
        return respuesta.json()
    return {}


def _resolver_titulo(consulta, titulo):
    saltos = {r["from"]: r["to"] for r in consulta.get("normalized", []) + consulta.get("redirects", [])}
    for _ in range(3):
        titulo = saltos.get(titulo, titulo)
    return titulo


def _es_pagina_de_comic(pagina):
    if not pagina or pagina.get("missing") or "disambiguation" in (pagina.get("pageprops") or {}):
        return False
    descripcion = (pagina.get("description") or "").lower()
    return any(k in descripcion for k in ("comic", "character", "superhero", "supervillain", "villain"))


@lru_cache(maxsize=32)
def localizar_articulos(personaje, universo=None):
    """En UNA petición: artículo del personaje y, si existe aparte, el de sus versiones alternativas."""
    principales = [c for c in (WIKI_TITULOS.get(personaje), f"{personaje} (character)",
                               f"{personaje} ({universo} Comics)" if universo else None, f"{personaje} (comics)", personaje) if c]
    alternativas = [f"Alternative versions of {personaje}", f"Alternative versions of the {personaje}"]
    consulta = _wiki({"action": "query", "titles": "|".join(principales + alternativas), "redirects": 1,
                      "prop": "description|pageprops"}).get("query", {})
    paginas = {p["title"]: p for p in consulta.get("pages", [])}
    principal = next((t for t in (_resolver_titulo(consulta, c) for c in principales)
                      if _es_pagina_de_comic(paginas.get(t))), None)
    if not principal:
        nucleo = nucleo_nombre(personaje) or normalizar_texto(personaje)
        busqueda = _wiki({"action": "query", "list": "search", "srlimit": 5,
                          "srsearch": f"{personaje} {universo or ''} Comics character"})
        principal = next((r["title"] for r in busqueda.get("query", {}).get("search", [])
                          if nucleo and nucleo in normalizar_texto(r["title"])), None)
    alternativo = None
    for candidato in alternativas:
        t = _resolver_titulo(consulta, candidato)  # a veces redirige al artículo principal: entonces no cuenta
        # "Alternative versions of Thor" redirige a "Thor", el dios nórdico: solo vale si es un artículo de
        # versiones alternativas o una página de cómic (si no, el guion se escribía sobre la mitología, inventado)
        valido = "alternative versions" in t.lower() or _es_pagina_de_comic(paginas.get(t))
        if paginas.get(t) and not paginas[t].get("missing") and t != principal and valido:
            alternativo = t
            break
    return principal, alternativo


@lru_cache(maxsize=64)
def _extracto(titulo):
    paginas = _wiki({"action": "query", "prop": "extracts", "explaintext": 1, "exsectionformat": "wiki",
                     "redirects": 1, "titles": titulo}).get("query", {}).get("pages", [])
    return (paginas[0].get("extract") or "") if paginas else ""


def _secciones(texto):
    partes = re.split(r"^(={2,5})\s*(.+?)\s*\1\s*$", texto, flags=re.MULTILINE)
    secciones = [(1, "Introduction", partes[0].strip())]
    for i in range(1, len(partes) - 2, 3):
        secciones.append((len(partes[i]), partes[i + 1].strip(), partes[i + 2].strip()))
    return secciones


def _fragmentos(texto, claves=None, ignoradas=SECCIONES_IGNORADAS):
    """Secciones (a cualquier nivel) cuyo título contiene alguna clave, con sus subsecciones.
    Sin claves: todas (en 'Alternative versions of X' cada sección es una versión distinta).
    Las subsecciones cortas se agrupan para que no se pierdan."""
    secciones = _secciones(texto)
    fragmentos, i = [], 0
    while i < len(secciones):
        nivel, titulo, cuerpo = secciones[i]
        nombre = titulo.lower()
        if nivel < 2 or any(k in nombre for k in ignoradas) or (claves and not any(k in nombre for k in claves)):
            i += 1
            continue
        grupo, j = [(titulo, cuerpo)], i + 1
        while j < len(secciones) and secciones[j][0] > nivel:
            if not any(k in secciones[j][1].lower() for k in ignoradas):
                grupo.append((f"{titulo} / {secciones[j][1]}", secciones[j][2]))
            j += 1
        largos = [(etiqueta, c) for etiqueta, c in grupo if len(c) >= 250]
        if largos:
            fragmentos += largos
        else:
            junto = "\n".join(f"{etiqueta.split(' / ')[-1]}: {c}" for etiqueta, c in grupo if c)
            if len(junto) >= 250:
                fragmentos.append((titulo, junto))
        i = j
    return fragmentos


def _recorte_inicio(texto, maximo):
    """Primeros párrafos hasta 'maximo' caracteres, cortando en un punto si hace falta."""
    resultado = ""
    for p in (p.strip() for p in texto.split("\n") if p.strip()):
        if len(resultado) + len(p) + 1 > maximo:
            if not resultado:
                corte = p[:maximo]
                resultado = corte[: corte.rfind(". ") + 1] or corte
            break
        resultado = f"{resultado}\n{p}" if resultado else p
    return resultado


def _recorte_aleatorio(cuerpo, maximo):
    """Ventana de párrafos seguidos (el mismo artículo da vídeos distintos). Empieza más a menudo donde pasan
    cosas —muertes, traiciones, secretos, cancelaciones— que en los párrafos de trámite."""
    parrafos = [p.strip() for p in cuerpo.split("\n") if len(p.strip()) > 60] or [cuerpo]
    total = sum(len(p) for p in parrafos)
    if total <= maximo:
        return "\n".join(parrafos)
    validos = [i for i in range(len(parrafos)) if sum(len(p) for p in parrafos[i:]) >= min(maximo * 0.6, total)]
    inicio = 0
    if validos:
        pesos = [1 + sum(parrafos[i].lower().count(k) for k in PALABRAS_DRAMA) for i in validos]
        inicio = rng.choices(validos, weights=pesos, k=1)[0]
    trozo, acumulado = [], 0
    for p in parrafos[inicio:]:
        if trozo and acumulado + len(p) > maximo:
            break
        trozo.append(p[:maximo])
        acumulado += len(p)
    return "\n".join(trozo)


def contexto_real(personaje, formato, videos, maximo=MAX_CONTEXTO):
    """Fragmento de Wikipedia para el guion. Devuelve (texto, etiqueta), (None, None) si no hay datos,
    o (None, "sin_alternativas") si se pidió un universo alternativo que no está documentado."""
    try:
        if personaje in JUEGOS:
            principal = JUEGOS[personaje][3]
            texto = _extracto(principal)
            if not texto:
                return None, None
            fragmentos = [(f"{principal} — {h}", c) for h, c in
                          _fragmentos(texto, SECCIONES_JUEGOS.get(formato), SECCIONES_IGNORADAS_JUEGOS)]
            if formato == "vj_record":  # sin ventas ni récords reales, la IA se los inventa (comprobado)
                fragmentos = [f for f in fragmentos if sum(f[1].lower().count(x) for x in PALABRAS_CIFRAS) >= 3]
            if not fragmentos and formato in ("vj_lore", "vj_polemica", "vj_record", "vj_secretos"):
                return None, "sin_seccion"  # el artículo no lo documenta: mejor otro formato que inventar
            if not fragmentos:
                fragmentos = [(f"{principal} — {h}", c) for h, c in
                              _fragmentos(texto, SECCIONES_JUEGOS["vj_curiosidades"], SECCIONES_IGNORADAS_JUEGOS)]
            if not fragmentos:  # cualquier sección con contenido antes que solo la introducción
                fragmentos = [(f"{principal} — {h}", c) for h, c in _fragmentos(texto, None, SECCIONES_IGNORADAS_JUEGOS)]
            if not fragmentos:
                fragmentos = [(f"{principal} — Introduction", _secciones(texto)[0][2])]
            alternativo = None
        else:
            principal, alternativo = localizar_articulos(personaje, universo_de(personaje))
            if not principal:
                return None, None
            fragmentos = []
        if personaje in JUEGOS:
            pass
        elif formato in ("what_if", "version_rota"):
            if alternativo:
                fragmentos = [(f"{alternativo} — {h}", c) for h, c in _fragmentos(_extracto(alternativo))]
            if not fragmentos:
                fragmentos = [(f"{principal} — {h}", c)
                              for h, c in _fragmentos(_extracto(principal), SECCIONES_FORMATO[formato])]
            if not fragmentos:
                return None, "sin_alternativas"
        else:
            texto = _extracto(principal)
            elegidos = (_fragmentos(texto, SECCIONES_FORMATO.get(formato, SECCIONES_FORMATO["nicho"]))
                        or _fragmentos(texto, SECCIONES_FORMATO["nicho"]))
            fragmentos = [(f"{principal} — {h}", c) for h, c in elegidos]
            if not fragmentos and texto:
                fragmentos = [(f"{principal} — Introduction", _secciones(texto)[0][2])]
        if not fragmentos:
            return None, None
    except Exception as e:
        print(f"   [!] Wikipedia no disponible ({str(e)[:80]}): sin datos reales no se escribe este tema.")
        return None, None
    clave = clave_personaje(personaje)
    usados = set()  # fragmentos ya contados de este tema (el historial guarda varios separados por "||")
    for v in videos:
        if v.get("wiki") and clave_personaje(v.get("personaje")) == clave:
            usados |= {normalizar_texto(x) for x in v["wiki"].split("||")}
    frescos = [f for f in fragmentos if normalizar_texto(f[0]) not in usados] or fragmentos

    def peso(fragmento):
        # Las secciones largas suelen ser las versiones/historias más famosas (= más visitas),
        # y las que tienen más "drama" dan mejores guiones que las de trámite
        texto_f = fragmento[1].lower()
        w = len(fragmento[1]) ** 0.6 * (1 + 0.4 * min(8, sum(texto_f.count(p) for p in PALABRAS_DRAMA)))
        if formato == "pelea_real":
            w *= 1 + sum(texto_f.count(p) for p in PALABRAS_PELEA)
        return w

    # Varios fragmentos (antes uno solo, al azar): la IA elige de ahí lo más impactante y, si una historia es corta,
    # tiene otras para hacer un "top" en vez de rellenar con inventos. La introducción siempre va: lo esencial.
    intro = _recorte_inicio(_secciones(_extracto(principal))[0][2], min(600, maximo // 4))
    presupuesto = maximo - len(intro)
    restantes, elegidos, usado = list(frescos), [], 0
    for cuota in ((0.6, 0.4) if len(restantes) > 1 else (1.0,)):
        f = rng.choices(restantes, weights=[peso(x) for x in restantes], k=1)[0]
        restantes.remove(f)
        trozo = _recorte_aleatorio(f[1], int(presupuesto * cuota))
        elegidos.append((f[0], trozo))
        usado += len(trozo)
    while restantes and presupuesto - usado > 700 and len(elegidos) < 6:  # sobró sitio: fragmentos cortos
        f = rng.choices(restantes, weights=[peso(x) for x in restantes], k=1)[0]
        restantes.remove(f)
        trozo = _recorte_aleatorio(f[1], presupuesto - usado)
        elegidos.append((f[0], trozo))
        usado += len(trozo)
    partes = [f"[{e}]\n{c}" for e, c in elegidos]
    if intro and not any(e.split(" — ")[-1] == "Introduction" for e, _ in elegidos):
        partes.insert(0, f"[{principal} — Introduction]\n{intro}")
    return "\n\n".join(partes), " || ".join(e for e, _ in elegidos)


def obtener_contexto(plan, videos):
    if not plan.get("personaje"):
        return None, None
    print("\n📚 Buscando datos reales en Wikipedia...")
    if plan.get("tematica") == "videojuegos":
        texto, etiqueta = contexto_real(plan["personaje"], plan["formato"], videos)
        if etiqueta == "sin_seccion":
            print(f"   ℹ️ Wikipedia no documenta '{plan['formato']}' para {plan['personaje']}: cambio a curiosidades.")
            plan["formato"] = "vj_curiosidades"
            texto, etiqueta = contexto_real(plan["personaje"], "vj_curiosidades", videos)
    elif plan.get("rival"):  # duelo: los poderes de los dos
        texto_a, etiqueta = contexto_real(plan["personaje"], "versus", videos, MAX_CONTEXTO // 2)
        texto_b, _ = contexto_real(plan["rival"], "versus", videos, MAX_CONTEXTO // 2)
        texto = "\n\n".join(t for t in (texto_a, texto_b) if t) or None
    else:
        texto, etiqueta = contexto_real(plan["personaje"], plan["formato"], videos)
        if etiqueta == "sin_alternativas":
            # Sin versiones alternativas documentadas, un "¿Qué pasaría si...?" acabaría inventado
            print("   ℹ️ No hay versiones alternativas documentadas: cambio a 'historia oscura' (hechos reales).")
            plan["formato"] = "oscuro"
            texto, etiqueta = contexto_real(plan["personaje"], "oscuro", videos)
        if not texto and plan["formato"] == "nicho":  # sin datos de este personaje de culto: probar con otros
            usados = {normalizar_texto(v.get("personaje")) for v in videos} | {normalizar_texto(plan["personaje"])}
            libres = [n for n in NICHO if normalizar_texto(n) not in usados]
            for otro in rng.sample(libres, k=min(2, len(libres))):
                texto, etiqueta = contexto_real(otro, "nicho", videos)
                if texto:
                    print(f"   ℹ️ Sin datos de {plan['personaje']}: cambio a {otro}.")
                    plan["personaje"] = otro
                    break
    print(f"   ✅ {etiqueta} ({len(texto)} caracteres)" if texto else "   ℹ️ Sin datos de Wikipedia para este tema.")
    return texto, (etiqueta if texto else None)
