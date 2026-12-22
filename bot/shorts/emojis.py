"""Acertijos con emojis: (nivel 1-4, emojis, respuesta). Escritos a mano: aquí no hay nada que se pueda inventar.

Los dibujos son de Noto Emoji (assets/emojis); si se añade un emoji nuevo: python scripts/descargar_emojis.py
"""

CATEGORIAS = {
    "peli": ("LA PELI", "películas"),
    "anime": ("EL ANIME", "animes"),
    "videojuego": ("EL VIDEOJUEGO", "videojuegos"),
    "heroe": ("EL PERSONAJE", "personajes de cómic"),
    "serie": ("LA SERIE", "series"),
}

ACERTIJOS = {
    "peli": [
        (1, "🦁👑", "El Rey León"), (1, "🚢🧊💔", "Titanic"), (1, "🐠🔍🌊", "Buscando a Nemo"),
        (1, "⚡👓🧙", "Harry Potter"), (1, "🤠🧸🚀", "Toy Story"), (1, "👸❄️⛄", "Frozen"),
        (2, "🦖🧬🏝️", "Jurassic Park"), (2, "💍🌋🧝", "El Señor de los Anillos"), (2, "🐀👨‍🍳🍲", "Ratatouille"),
        (2, "🎈🏠👴", "Up"), (2, "🐼🥋🍜", "Kung Fu Panda"), (2, "🚗⚡⏰", "Volver al Futuro"),
        (2, "🤖🌱🚀", "WALL·E"), (2, "🤡🎈🌧️", "It"), (2, "👹🐴🏰", "Shrek"),
        (3, "💊🕶️💻", "Matrix"), (3, "👽🚲🌕", "E.T."), (3, "👨‍🚀🌽⏳", "Interestelar"),
        (3, "🦈🏖️😱", "Tiburón"), (3, "🏃🍫🪶", "Forrest Gump"), (3, "🦍🏙️✈️", "King Kong"),
        (4, "🪓🏨❄️", "El Resplandor"), (4, "🧼👊🤐", "El Club de la Pelea"), (4, "🐑🤫🍷", "El Silencio de los Inocentes"),
        (4, "💤🌀🏙️", "El Origen"), (4, "👦👀👻", "El Sexto Sentido"), (4, "🏝️🏐🧔", "Náufrago"),
    ],
    "anime": [
        (1, "👒🏴‍☠️🍖", "One Piece"), (1, "🍥🦊🥷", "Naruto"), (1, "🐉🟠🐒", "Dragon Ball"),
        (1, "🐭⚡🧢", "Pokémon"), (2, "📓💀🍎", "Death Note"), (2, "👊🦲🛒", "One Punch Man"),
        (2, "👹🗡️🌊", "Demon Slayer"), (2, "🌙👧🎀", "Sailor Moon"), (2, "🧱🏰🧍", "Attack on Titan"),
        (3, "🪚😈🐶", "Chainsaw Man"), (3, "🕵️👧🥜", "Spy x Family"), (3, "🦾⚗️👬", "Fullmetal Alchemist"),
        (3, "🎣👦⚡", "Hunter x Hunter"), (3, "🏀👨‍🦰🔥", "Slam Dunk"), (3, "🥦💪🏫", "My Hero Academia"),
        (4, "🍓🗡️👻", "Bleach"), (4, "☕👁️🍽️", "Tokyo Ghoul"), (4, "🏐🍊🐦", "Haikyuu!!"),
        (4, "🤖👦🐧", "Evangelion"), (4, "🚀🤠🎷", "Cowboy Bebop"),
    ],
    "videojuego": [
        (1, "🍄👨‍🔧🏰", "Super Mario"), (1, "🦔💨💍", "Sonic"), (1, "⛏️💎🧱", "Minecraft"),
        (1, "🟡👻🍒", "Pac-Man"), (1, "🪂🔫🕺", "Fortnite"), (2, "🚀🔪🤫", "Among Us"),
        (2, "🌻🧟🏡", "Plants vs. Zombies"), (2, "🐦😡🐷", "Angry Birds"), (2, "🚗⚽🥅", "Rocket League"),
        (2, "🐻🍕🔦", "Five Nights at Freddy's"), (2, "🦍🛢️🍌", "Donkey Kong"),
        (3, "🧝🗡️🐔", "The Legend of Zelda"), (3, "🪓👨‍👦❄️", "God of War"), (3, "🍄👧🎸", "The Last of Us"),
        (3, "🐺⚔️🧙", "The Witcher"), (3, "🤠🐎🌅", "Red Dead Redemption"), (3, "🌾🐔🎣", "Stardew Valley"),
        (4, "🐍📦🚬", "Metal Gear Solid"), (4, "🍰🌀🤖", "Portal"), (4, "☕😈🎲", "Cuphead"),
        (4, "💀❤️🍝", "Undertale"), (4, "🌂🧟🌿", "Resident Evil"), (4, "🦊✈️🐸", "Star Fox"),
    ],
    "heroe": [
        (1, "🕷️🏙️📸", "Spider-Man"), (1, "🦇🌃🚗", "Batman"), (1, "🟢💪😡", "Hulk"),
        (1, "🔨⚡🌩️", "Thor"), (1, "🛡️⭐🧊", "Capitán América"), (2, "🦾💰🚀", "Iron Man"),
        (2, "🔱🌊🐟", "Aquaman"), (2, "⚡🏃🔴", "Flash"), (2, "🃏🤡💚", "Joker"), (2, "🐜👨🔬", "Ant-Man"),
        (3, "🧤💎🟣", "Thanos"), (3, "🖤👅🦷", "Venom"), (3, "🔮🧙🌀", "Doctor Strange"),
        (3, "💚💍🏮", "Linterna Verde"), (3, "🐱💎🌃", "Catwoman"), (3, "🌳🗣️🚀", "Groot"),
        (4, "💀🔥🏍️", "Ghost Rider"), (4, "🌙🧣🥊", "Moon Knight"), (4, "🦯😈⚖️", "Daredevil"),
        (4, "❄️🎩🐧", "El Pingüino"),
    ],
    "serie": [
        (1, "🧽🍍🌊", "Bob Esponja"), (1, "🦑🔺🟢", "El Juego del Calamar"), (1, "🍩🍺📺", "Los Simpson"),
        (2, "🐉👑❄️", "Game of Thrones"), (2, "🚲🔦🙃", "Stranger Things"), (2, "🧟🏹🚶", "The Walking Dead"),
        (2, "💰🎭🏦", "La Casa de Papel"), (3, "🧪👨‍🦲💎", "Breaking Bad"), (3, "🥒👴🛸", "Rick y Morty"),
        (3, "👶🟢🚀", "The Mandalorian"), (3, "🖤🎻🕸️", "Merlina"), (4, "✈️🏝️🔢", "Lost"),
        (4, "🏝️👗🧬", "Orphan Black"), (4, "🧔⚔️🛶", "Vikings"), (4, "🩸🔪🧪", "Dexter"),
        (4, "🧠🔍🎻", "Sherlock"),
    ],
}


def separar(emojis):
    """'🏴‍☠️🍖' -> ['🏴‍☠️', '🍖'] (une las secuencias con ZWJ y los selectores de variación)."""
    grupos = []
    for c in emojis:
        if grupos and (c in "\ufe0f\u200d" or grupos[-1].endswith("\u200d") or 0x1F3FB <= ord(c) <= 0x1F3FF):
            grupos[-1] += c
        else:
            grupos.append(c)
    return grupos


def archivo(emoji):
    return "emoji_u" + "_".join(f"{ord(c):04x}" for c in emoji if c != "\ufe0f") + ".png"
