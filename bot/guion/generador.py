# -*- coding: utf-8 -*-
"""Generación del guion: pide el guion, lo verifica contra los datos y elige el mejor gancho.

Comprobaciones locales (cifras que no están en los datos, citas inventadas, nombres traducidos) más
una segunda llamada a la IA que verifica escena a escena."""

import asyncio
import re
from collections import defaultdict

from bot.catalogo.consultas import nombre_es
from bot.catalogo.juegos import JUEGOS
from bot.config import (
    INTENTOS_GUION, MAX_TOKENS_VERIFICACION, MIN_ESCENAS, MODELO_GUION, MODELO_RESERVA, VERIFICAR_HECHOS,
)
from bot.guion.llm import extraer_json, imprimir_uso, pedir_a_groq
from bot.guion.normalizacion import asegurar_nombre_en_titulo, normalizar_guion, rematar_guion
from bot.guion.prompts import (
    construir_prompt_usuario, ESQUEMA_VERIFICACION, prompt_sistema, PROMPT_VERIFICADOR, texto_ejemplos,
)
from bot.utils import limpiar_texto, normalizar_texto, recortar, sin_asteriscos


async def verificar_guion(datos, contexto, videos):
    """2.ª llamada: ¿lo que cuenta cada escena está en los DATOS? + nota de cada gancho candidato.
    Devuelve ({n.º de escena: motivo} de las no respaldadas, {índice de gancho: (respaldado, nota)}),
    o None si no se pudo verificar (entonces solo valen las escenas cuya cita aparece literal en los DATOS)."""
    if not VERIFICAR_HECHOS or not contexto:
        return None
    escenas = "\n".join(f"{n}. {sin_asteriscos(e['texto'])}\n   CITA: {e.get('cita') or '(ninguna)'}"
                        for n, e in enumerate(datos["escenas"], start=1))
    ganchos = "\n".join(f"{n}. {sin_asteriscos(g)}" for n, g in enumerate(datos["ganchos"], start=1))
    mensajes = [{"role": "system", "content": PROMPT_VERIFICADOR.format(ejemplos=texto_ejemplos(videos))},
                {"role": "user", "content": f"DATOS:\n<<<\n{contexto}\n>>>\n\nESCENAS:\n{escenas}\n\nGANCHOS:\n{ganchos}"}]
    try:
        respuesta, modelo = await pedir_a_groq(mensajes, [MODELO_GUION, MODELO_RESERVA], esquema=ESQUEMA_VERIFICACION,
                                               nombre="verificacion", max_tokens=MAX_TOKENS_VERIFICACION,
                                               temperatura=0.0)
        imprimir_uso(respuesta)
        resultado = extraer_json(respuesta.choices[0].message.content) or {}
    except Exception as e:
        print(f"   [!] No se pudo verificar con la IA (se exige la cita literal de cada escena): {str(e)[:160]}")
        return None
    total = len(datos["escenas"])
    malas, notas = {}, {}
    for x in resultado.get("escenas") or []:
        if isinstance(x, dict) and x.get("respaldada") is False and isinstance(x.get("n"), int) and 1 <= x["n"] <= total:
            malas[x["n"]] = recortar(limpiar_texto(x.get("motivo")), 120) or "no está en los DATOS"
    for x in resultado.get("ganchos") or []:
        if isinstance(x, dict) and isinstance(x.get("n"), int) and 1 <= x["n"] <= len(datos["ganchos"]):
            nota = x.get("nota") if isinstance(x.get("nota"), int) else 0
            notas[x["n"] - 1] = (x.get("respaldado") is not False, max(0, min(10, nota)))
    if modelo != MODELO_GUION and not datos["escenas"][-1].get("cita"):
        malas.pop(total, None)  # el modelo de reserva marca la pregunta final como "sin respaldo": no afirma nada
    return malas, notas


def etiqueta_plan(plan):
    texto = f"{plan['personaje']} · {plan['formato']}" + (" · 🎮" if plan.get("tematica") == "videojuegos" else "")
    if plan.get("rival"):
        texto += f" vs {plan['rival']}"
    if plan.get("secuela_de"):
        texto += f" · Parte {plan['parte']}"
    if plan.get("tendencia"):
        texto += f" · 🔥 de moda x{plan['tendencia']}"
    if plan.get("exploracion"):
        texto += " · exploración"
    return texto


def _numeros(texto):
    """Cifras de un texto sin separadores: '1.500', '1,500' y '1 500' -> '1500'; '81 million' -> '81'.
    (Groq escribe los miles con espacio, como en español: sin esto '9 860' se leía como '9' y '860'.)"""
    cifras = re.findall(r"\d{1,3}(?:[   .,]\d{3})+(?!\d)|\d[\d.,]*\d|\d", str(texto or ""))
    return {re.sub(r"[   .,]", "", n).lstrip("0") or "0" for n in cifras}


def numeros_permitidos(datos, contexto, plan):
    """Cifras que el guion puede decir: las de los DATOS, las del nombre del tema y las cuentas 1-3 («3 versiones»)."""
    tema = datos.get("personaje") or ""
    permitidos = _numeros(contexto) | _numeros(tema) | _numeros(plan.get("parte")) | _numeros(plan.get("rival"))
    permitidos |= _numeros(nombre_es(tema)) | {"1", "2", "3"}
    if tema in JUEGOS:
        permitidos |= _numeros(JUEGOS[tema][0]) | _numeros(JUEGOS[tema][3])
    return permitidos


def cifras_fuera(texto, permitidos):
    """Números de un texto que no aparecen en los DATOS de Wikipedia. gpt-oss se inventa ventas, años y récords
    aunque se le prohíba (comprobado con Master Chief: '81 millones', '100 mil visitantes'...)."""
    return _numeros(sin_asteriscos(texto)) - permitidos


def _trios(tokens):
    return {tuple(tokens[i:i + 3]) for i in range(len(tokens) - 2)}


def cita_en_datos(cita, trios_datos):
    """¿La cita (4 palabras o más) está en los DATOS? Vale si al menos el 60 % de sus tríos de palabras seguidas
    aparecen tal cual: la IA a veces cambia una palabra o un tiempo verbal al copiar («sacrifice» → «sacrifices»)."""
    tokens = normalizar_texto(cita).split()
    if len(tokens) < 4:
        return False
    trios = _trios(tokens)
    return sum(1 for t in trios if t in trios_datos) / len(trios) >= 0.6


_NOMBRE_PROPIO = re.compile(r"\b([A-ZÁÉÍÓÚ][a-záéíóúñ]+)\s+([A-ZÁÉÍÓÚ][a-záéíóúñ]+)\b")


TITULOS_TRADUCIDOS = {"capitan", "capitana", "princesa", "principe", "doctor", "doctora", "senor", "senora", "rey",
                      "reina", "mister", "miss", "sir", "lord", "lady", "general", "coronel", "sargento", "agente",
                      "profesor", "profesora", "hermano", "hermana", "tio", "tia", "don", "dona", "san", "santa",
                      # lugares que se traducen: "Nueva York" por "New York" no es un nombre mal copiado
                      "nueva", "nuevo", "gran", "isla", "islas", "monte", "puerto", "cabo", "lago", "rio", "ciudad",
                      "costa", "bahia", "norte", "sur", "oeste", "torre", "estrella", "planeta", "imperio"}


ARTICULOS_EN = {"the", "a", "an", "in", "on", "at", "of", "and", "but", "however", "after", "when", "while",
                "during", "this", "that", "his", "her", "its", "their", "both", "some"}


ARTICULOS_ES = {"el", "la", "los", "las", "un", "una", "del", "al", "en", "con", "por", "para", "pero", "cuando",
                "tras", "este", "esta", "ese", "esa", "sus", "ambos"}


def nombres_cambiados(datos, contexto):
    """Nombre + apellido del guion cuyo apellido sí está en los DATOS pero con otro nombre:
    'Hideo Miyazaki' cuando Wikipedia dice 'Hidetaka Miyazaki' (gpt-oss lo hacía a menudo).
    Devuelve {n.º de escena: aviso}."""
    if not contexto:
        return {}
    en_datos = defaultdict(set)
    for nombre, apellido in _NOMBRE_PROPIO.findall(contexto):
        en_datos[apellido].add(nombre)
    from difflib import SequenceMatcher
    errores = {}
    for n, e in enumerate(datos["escenas"], start=1):
        for nombre, apellido in _NOMBRE_PROPIO.findall(sin_asteriscos(e["texto"])):
            # "The Carroll" o "However Ito" no son nombres: "El Carroll" es el artículo traducido, no un error
            reales = {r for r in en_datos.get(apellido, set()) if normalizar_texto(r) not in ARTICULOS_EN}
            if (not reales or nombre in reales or len(nombre) < 3 or normalizar_texto(nombre) in TITULOS_TRADUCIDOS
                    or normalizar_texto(nombre) in ARTICULOS_ES):
                continue
            # Parecido pero distinto = el mismo nombre mal copiado (Hideo/Hidetaka: 0,61). Muy distinto = otra cosa.
            # Traducciones como Princesa/Princess (0,88) se quedan por encima; Masashi/Masahiro (0,80) sí cuenta.
            parecido = max(SequenceMatcher(None, normalizar_texto(nombre), normalizar_texto(r)).ratio() for r in reales)
            if 0.4 <= parecido < 0.85:
                errores[n] = (f"el nombre «{nombre} {apellido}» está mal copiado (en los DATOS: "
                              f"{' / '.join(sorted(f'{r} {apellido}' for r in reales))})")
    return errores


NOTA_GANCHO_FLOJO = 5  # por debajo, se pide otro guion con un gancho mejor (si quedan intentos)


async def revisar_guion(datos, plan, contexto, trios_datos, videos):
    """Comprueba el guion contra los DATOS y lo arregla en local cuando se puede (sin gastar otra llamada):
    elige el mejor gancho respaldado, quita las escenas intermedias sin respaldo y deja la pregunta final sola si
    su remate no está en los DATOS. Devuelve la lista de avisos para pedir una reescritura (vacía = guion válido)."""
    escenas = datos["escenas"]
    total = len(escenas)
    permitidos = numeros_permitidos(datos, contexto, plan)
    malas = {}  # n.º de escena (desde 1) -> motivo
    for n, e in enumerate(escenas, start=1):
        fuera = cifras_fuera(e["texto"], permitidos)
        if fuera:
            malas[n] = f"la cifra {', '.join(sorted(fuera))} no aparece en los DATOS"
    for n, aviso in nombres_cambiados(datos, contexto).items():
        malas.setdefault(n, aviso)
    sin_cita = [n for n, e in enumerate(escenas, start=1) if n < total and not cita_en_datos(e.get("cita"), trios_datos)]

    veredicto = await verificar_guion(datos, contexto, videos)
    if veredicto is None:  # sin verificador: la prueba es que la cita esté de verdad en los DATOS
        notas = {}
        for n in sin_cita:
            malas.setdefault(n, "su cita no aparece en los DATOS")
    else:
        for n, motivo in veredicto[0].items():
            malas.setdefault(n, motivo)
        notas = veredicto[1]
    if malas:
        print("   [!] Sin respaldo en Wikipedia: " + "; ".join(f"escena {n}: {m}" for n, m in sorted(malas.items())) + ".")

    # --- gancho: el candidato respaldado con mejor nota (a igualdad, el original)
    candidatos = []
    for i, g in enumerate(datos["ganchos"]):
        respaldado, nota = notas.get(i, (i == 0, 5))
        if i == 0 and 1 in malas:
            respaldado = False
        if respaldado and not cifras_fuera(g, permitidos) and (i == 0 or veredicto is not None):
            candidatos.append((nota, -i, g))
    if candidatos:
        nota, menos_i, texto = max(candidatos)
        if menos_i != 0:
            print(f"   🎣 Gancho elegido (nota {nota}/10, mejor que el original): {sin_asteriscos(texto)}")
            escenas[0]["texto"] = texto
        elif veredicto is not None:
            print(f"   🎣 Gancho: nota {nota}/10.")
        datos["nota_gancho"] = nota
        malas.pop(1, None)
    else:
        malas.setdefault(1, "el gancho no está respaldado por los DATOS")

    # --- pregunta final: si su remate no está en los DATOS, se queda solo la pregunta (no afirma nada)
    if total in malas:
        preguntas = re.findall(r"¿[^¿?]+\?", escenas[-1]["texto"])
        if preguntas:
            escenas[-1].update(texto=preguntas[-1], cita="")
            malas.pop(total)

    # --- escenas intermedias sin respaldo: se quitan si aún queda un vídeo completo
    intermedias = sorted(n for n in malas if 1 < n < total)
    if intermedias and total - len(intermedias) >= MIN_ESCENAS:
        for n in reversed(intermedias):
            escenas.pop(n - 1)
            malas.pop(n)
        print(f"   ✂️ Quito {'la escena' if len(intermedias) == 1 else 'las escenas'} "
              f"{', '.join(map(str, intermedias))}: el resto está comprobado en Wikipedia.")

    # --- título y rótulo con cifras que no están en los DATOS: se rehacen a partir del gancho ya comprobado
    gancho = sin_asteriscos(escenas[0]["texto"])
    for campo in ("titulo_youtube", "titulo_pantalla"):
        if any(not (x.isdigit() and int(x) <= 10) for x in cifras_fuera(datos.get(campo), permitidos)):
            if campo == "titulo_youtube":
                datos[campo] = asegurar_nombre_en_titulo(recortar(gancho.rstrip(".!…"), 80), datos["personaje"])
            else:
                datos[campo] = " ".join(gancho.split()[:6]).upper().rstrip(".,:;…")
    if not malas:
        return []
    detalle = "; ".join(f"escena {n}: {m}" for n, m in sorted(malas.items()))
    return [f"Estas escenas cuentan cosas que NO están en los DATOS ({detalle}). Cámbialas por hechos que sí "
            f"aparezcan en los DATOS, aunque sean menos espectaculares (si hace falta, cambia de historia), y copia "
            f"en «cita» la frase exacta que los demuestra. Deja como están las escenas que no te señalo."]


async def generar_guion(plan, videos, contexto):
    base = [
        {"role": "system", "content": prompt_sistema(plan, videos)},
        {"role": "user", "content": construir_prompt_usuario(plan, videos, contexto)},
    ]
    trios_datos = _trios(normalizar_texto(contexto).split())
    mensajes = base
    mejor = None  # guion ya comprobado pero con el gancho flojo: se usa si el siguiente intento no lo mejora
    for intento in range(1, INTENTOS_GUION + 1):
        print(f"\n🧠 GENERANDO GUION [{etiqueta_plan(plan)}] — intento {intento}/{INTENTOS_GUION}")
        try:
            respuesta, _ = await pedir_a_groq(mensajes, [MODELO_GUION])
            imprimir_uso(respuesta)
            contenido = respuesta.choices[0].message.content
            datos = normalizar_guion(extraer_json(contenido), plan)
        except Exception as e:
            print(f"   [!] Error en la llamada de guion: {str(e)[:300]}")
            await asyncio.sleep(3 * intento)
            continue
        if not datos:
            print("   [!] El guion llegó incompleto; reintentando.")
            mensajes = base
            continue
        avisos = await revisar_guion(datos, plan, contexto, trios_datos, videos)
        if not avisos:
            nota = datos.get("nota_gancho", NOTA_GANCHO_FLOJO)
            if mejor is None or nota > mejor.get("nota_gancho", 0):
                mejor = datos
            if nota >= NOTA_GANCHO_FLOJO or intento == INTENTOS_GUION:
                break
            print(f"   [!] Gancho flojo (nota {nota}/10): pido otro guion con un gancho más fuerte.")
            avisos = [f"El guion es correcto, pero el gancho es flojo (nota {nota} de 10): casi todos deslizarían. "
                      f"Busca en los DATOS un hecho más extremo o sorprendente para abrir (si hace falta, cambia de "
                      f"historia) y escríbelo en una frase concreta, con el nombre del personaje o juego."]
        mensajes = base + [
            {"role": "assistant", "content": contenido},
            {"role": "user", "content": " ".join(avisos) + " Reescribe el guion completo con el mismo JSON."},
        ]
    if mejor:
        return rematar_guion(mejor, plan)
    print("   [!] Ningún guion pasó la comprobación de datos: no se publica nada inventado.")
    return None
