# -*- coding: utf-8 -*-
"""Formatos de vídeo de cómics (curiosidades, versus, origen...), series con número y secciones de Wikipedia por formato."""


# Pesos revisados con los 157 vídeos del canal (nov. 2026): los duelos y "¿qué pasaría si...?" son lo que más gente
# retiene en el primer segundo (54-65 %) y los personajes de nicho también enganchan ("Este es X, capaz de…": 54-56 %);
# las "historias oscuras" contadas de forma vaga son lo que más se desliza (30-32 %). Las visitas reales siguen
# ajustándolos solas. "guia" = el enfoque (qué buscar en los DATOS), no un guion paso a paso.
FORMATOS = {
    "what_if": {
        "peso": 3.5,
        "nombre": "¿Qué pasaría si...? (universo alternativo)",
        "guia": "Universos alternativos REALES (What If, Elseworlds, Marvel Zombies, DCeased, Injustice, Old Man "
                "Logan, Kingdom Come...) donde {p} cambia, se corrompe, pierde el control o muere. Si una sola "
                "versión no da para todas las escenas, cuenta las 2 o 3 más bestias.",
    },
    "pelea_real": {
        "peso": 3.0,
        "nombre": "Su pelea real más brutal",
        "guia": "El combate más brutal que {p} tuvo DE VERDAD en un cómic oficial contra un rival conocido que "
                "aparezca en los DATOS: cómo empezó, el momento más salvaje, el giro y quién ganó. "
                "Pregunta final: quién gana la revancha, con los dos nombres.",
    },
    "versus": {
        "peso": 3.5,
        "nombre": "Duelo a muerte",
        "guia": "Análisis de un duelo hipotético: {p} contra {rival}. Escríbelo en condicional (ganaría, podría) y "
                "apoya cada argumento en un poder, una hazaña o una debilidad REAL de los DATOS; no narres una pelea "
                "inventada como si hubiera pasado. Gancho: «¿Quién gana: {p} o {rival}?» o la hazaña real que lo "
                "decide. Reparte las escenas entre los dos, guarda la carta decisiva para el final y da tu "
                "veredicto. Pregunta final: «¿{p} o {rival}?».",
    },
    "oscuro": {
        "peso": 2.0,
        "nombre": "Su historia más oscura",
        "guia": "Lo más oscuro y perturbador que {p} ha hecho o ha sufrido en un cómic oficial: qué pasó exactamente, "
                "quién lo causó y cómo terminó. Hechos concretos, no adjetivos.",
    },
    "version_rota": {
        "peso": 2.0,
        "nombre": "Su versión más rota",
        "guia": "Las versiones alternativas más poderosas o retorcidas de {p}, con su nombre real: qué las creó, "
                "qué hicieron y si alguien pudo pararlas.",
    },
    "curiosidades": {
        "peso": 2.0,
        "nombre": "Datos que casi nadie sabe",
        "guia": "Los datos reales más sorprendentes y menos conocidos de {p}: de su historia en los cómics, de sus "
                "poderes o de cómo se creó. Del más curioso al más loco.",
    },
    "tragedia": {
        "peso": 1.5,
        "nombre": "Su peor día",
        "guia": "La peor traición o tragedia real que sufrió {p} en los cómics: quién le hizo qué, el detalle más "
                "cruel y cómo le cambió.",
    },
    "debilidad": {
        "peso": 2.0,
        "nombre": "Su debilidad más absurda o peligrosa",
        "guia": "Las debilidades, límites o derrotas más sorprendentes de {p} que sean canon: de dónde vienen, cómo "
                "funcionan y quién las aprovechó.",
    },
    "poder_oculto": {
        "peso": 2.0,
        "nombre": "El poder que nadie recuerda",
        "guia": "Poderes, habilidades o hazañas reales de {p} que casi nadie recuerda y que lo hacen mucho más "
                "peligroso: cuándo los usó y qué consiguió con ellos.",
    },
    "absurdo": {
        "peso": 1.0,  # sin historia absurda en los DATOS, la IA se la inventa (Iron Man "tostadora"): poco peso
        "nombre": "Momento absurdo pero canon",
        "guia": "Lo más ridículo o surrealista que le ha pasado de verdad a {p} en un cómic oficial y que aparezca "
                "en los DATOS; si no traen nada así, cuenta los hechos más raros que sí aparezcan.",
    },
}

FORMATO_NICHO = {
    "nombre": "Personaje de culto con poderes alucinantes",
    # Estos ganchos retienen al 54-56 %: se mantiene la fórmula "Este es X, el … capaz de …"
    "guia": "Preséntalo desde cero a alguien que no lo conoce. Gancho: «Este es {p}, el [héroe o villano] de "
            "[su editorial] capaz de [su poder o hazaña más loca]». Después: de dónde salió, cómo funcionan sus "
            "poderes y lo más bestia que ha hecho según los DATOS. Pregunta final: «¿Merece su propia película: "
            "sí o no?».",
}

# Series con número ("¿Quién gana? #12"): crean hábito y la gente se suscribe para no perderse el siguiente.
# Cada formato pertenece a una serie; el número sale del historial (el mayor EPISODIO de esa serie + 1) y va en el
# título, en una insignia en pantalla y en la descripción.
SERIES = True
SERIE_DE_FORMATO = {
    "versus": "¿Quién gana?", "pelea_real": "¿Quién gana?",
    "what_if": "¿Qué pasaría si...?",
    "oscuro": "Cómics oscuros", "tragedia": "Cómics oscuros", "version_rota": "Cómics oscuros",
    "curiosidades": "Datos que nadie sabe", "poder_oculto": "Datos que nadie sabe",
    "debilidad": "Datos que nadie sabe", "absurdo": "Datos que nadie sabe",
    "nicho": "Personajes olvidados",
    "vj_curiosidades": "Secretos gamer", "vj_secretos": "Secretos gamer", "vj_desarrollo": "Secretos gamer",
    "vj_lore": "Secretos gamer", "vj_record": "Secretos gamer", "vj_polemica": "Secretos gamer",
}

# Sección de Wikipedia que mejor alimenta cada formato
SECCIONES_FORMATO = {
    "what_if": ("alternative versions", "alternate versions", "other versions"),
    "version_rota": ("alternative versions", "alternate versions", "other versions"),
    "poder_oculto": ("powers and abilities", "abilities", "powers"),
    "debilidad": ("powers and abilities", "weakness", "abilities"),
    "versus": ("powers and abilities", "abilities", "powers"),
    "curiosidades": ("publication history", "creation", "development", "concept", "legacy", "cultural impact"),
    "oscuro": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "tragedia": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "pelea_real": ("fictional character biography", "biography", "fictional history", "hosts", "storylines"),
    "absurdo": ("fictional character biography", "publication history", "biography"),
    "nicho": ("powers and abilities", "fictional character biography", "publication history", "biography"),
}
