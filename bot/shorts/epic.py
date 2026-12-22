"""Juegos de pago que Epic Games regala: solo los que estarán gratis a la hora de publicar."""

import logging
from datetime import datetime, timedelta, timezone

from bot.shorts.steam import limpiar_nombre, pedir

log = logging.getLogger(__name__)

URL = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"


def _fecha(texto):
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def regalos(publicacion=None, horas_minimas=8):
    """[(nombre, precio original en USD, fin)] de los juegos gratis en `publicacion` a los que les queda un rato."""
    momento = publicacion or datetime.now(timezone.utc)
    datos = pedir(URL, locale="es-MX", country="US", allowCountries="US").json()
    resultado = []
    for e in datos["data"]["Catalog"]["searchStore"]["elements"]:
        nombre = limpiar_nombre(e.get("title"))
        if not nombre or "mystery" in nombre.lower():
            continue
        promos = e.get("promotions") or {}
        ofertas = [o for clave in ("promotionalOffers", "upcomingPromotionalOffers")
                   for grupo in promos.get(clave) or [] for o in grupo.get("promotionalOffers") or []]
        for o in ofertas:
            if (o.get("discountSetting") or {}).get("discountPercentage") != 0 or not o.get("endDate"):
                continue
            if _fecha(o["startDate"]) <= momento and _fecha(o["endDate"]) >= momento + timedelta(hours=horas_minimas):
                precio = ((e.get("price") or {}).get("totalPrice") or {}).get("originalPrice") or 0
                resultado.append((nombre, precio / 100, _fecha(o["endDate"])))
                break
    return resultado
