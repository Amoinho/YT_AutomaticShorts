# -*- coding: utf-8 -*-
"""Credenciales de YouTube y descarga de visitas y retención (Data API + Analytics API)."""

import os
import time
from datetime import datetime

from bot.config import RUTA_CLIENT_SECRETS, RUTA_TOKEN_YOUTUBE, SCOPES_YOUTUBE, YOUTUBE_API_KEY
from bot.historial import edad_horas, id_valido


def obtener_credenciales_youtube(permitir_navegador):
    try:
        import pickle
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print("   [!] Faltan las librerías de Google (pip install -r requirements.txt).")
        return None

    creds = None
    if os.path.exists(RUTA_TOKEN_YOUTUBE):
        try:
            with open(RUTA_TOKEN_YOUTUBE, "rb") as f:
                creds = pickle.load(f)
        except Exception as e:
            print(f"   [!] token_youtube.pickle ilegible: {e}")

    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(RUTA_TOKEN_YOUTUBE, "wb") as f:
                pickle.dump(creds, f)
            return creds
        except Exception as e:
            print(f"   [!] No se pudo renovar el token de YouTube: {e}")

    if not permitir_navegador or os.getenv("GITHUB_ACTIONS") or not os.path.exists(RUTA_CLIENT_SECRETS):
        print("   [!] No hay un token de YouTube válido. Ejecuta obtener_token.py en tu PC y actualiza el token en GitHub.")
        return None
    flow = InstalledAppFlow.from_client_secrets_file(RUTA_CLIENT_SECRETS, SCOPES_YOUTUBE)
    creds = flow.run_local_server(port=0)
    with open(RUTA_TOKEN_YOUTUBE, "wb") as f:
        pickle.dump(creds, f)
    return creds


_creds_youtube = None


def crear_servicio_youtube(permitir_navegador=True):
    global _creds_youtube
    creds = obtener_credenciales_youtube(permitir_navegador)
    if not creds:
        return None
    _creds_youtube = creds
    try:
        from googleapiclient.discovery import build
        return build("youtube", "v3", credentials=creds, cache_discovery=False)
    except Exception as e:
        print(f"   [!] No se pudo iniciar la API de YouTube: {e}")
        return None


def leer_estadisticas_api(servicio, ids):
    resultado = {}
    for i in range(0, len(ids), 50):
        resp = servicio.videos().list(part="statistics", id=",".join(ids[i:i + 50]), maxResults=50).execute()
        for item in resp.get("items", []):
            s = item.get("statistics", {})
            resultado[item["id"]] = {
                "views": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)),
                "comentarios": int(s.get("commentCount", 0)),
            }
    return resultado


def actualizar_estadisticas(videos, stats, youtube):
    """Descarga las visitas reales (1 unidad de cuota por cada 50 vídeos). Devuelve True si cambió algo."""
    ahora = time.time()
    ids = [v["video_id"] for v in videos
           if id_valido(v.get("video_id")) and ahora - stats.get(v["video_id"], {}).get("ts", 0) > 6 * 3600]
    if not ids:
        return False

    servicios = []
    if youtube is not None:
        servicios.append(("token", youtube))
    if YOUTUBE_API_KEY:
        try:
            from googleapiclient.discovery import build
            servicios.append(("api_key", build("youtube", "v3", developerKey=YOUTUBE_API_KEY, cache_discovery=False)))
        except Exception:
            pass

    for nombre, servicio in servicios:
        try:
            datos = leer_estadisticas_api(servicio, ids)
        except Exception as e:
            texto = str(e)
            if nombre == "token" and ("insufficient" in texto.lower() or "403" in texto):
                print("   ℹ️ El token de YouTube solo tiene permiso de subida. Para que el bot aprenda de tus visitas,\n"
                      "      ejecuta scripts/obtener_token.py otra vez y sube el token_youtube.pickle nuevo al repositorio.")
            else:
                print(f"   [!] No se pudieron leer las visitas ({nombre}): {texto[:160]}")
            continue
        for vid in ids:
            if vid in datos:
                stats[vid] = {**stats.get(vid, {}), **datos[vid], "ts": ahora}
            else:
                stats.setdefault(vid, {})["ts"] = ahora  # borrado o privado
        print(f"   📈 Visitas actualizadas de {len(datos)} vídeos.")
        return True
    return False


def _consulta_analytics(servicio, **kwargs):
    return servicio.reports().query(ids="channel==MINE", startDate="2020-01-01",
                                    endDate=datetime.now().strftime("%Y-%m-%d"), **kwargs).execute()


def actualizar_retencion(videos, stats):
    """Retención real (YouTube Analytics): enganche (engagedViews / views = los que no deslizan al empezar),
    % medio visto, segundos medios y curva de audiencia.
    YouTube tarda ~2-3 días en tener estos datos: solo se piden para vídeos de más de 48 h, una vez al día,
    y se dejan de pedir a los 21 días (ya no cambian). Devuelve True si cambió algo."""
    if _creds_youtube is None:
        return False
    ahora = time.time()
    ids = [v["video_id"] for v in videos
           if id_valido(v.get("video_id")) and 48 <= edad_horas(v) <= 21 * 24
           and ahora - stats.get(v["video_id"], {}).get("ret_ts", 0) > 20 * 3600]
    if not ids:
        return False
    try:
        from googleapiclient.discovery import build
        servicio = build("youtubeAnalytics", "v2", credentials=_creds_youtube, cache_discovery=False)
        filas = []
        for i in range(0, len(ids), 50):
            lote = ids[i:i + 50]
            resp = _consulta_analytics(servicio, dimensions="video", filters="video==" + ",".join(lote),
                                       metrics="views,engagedViews,averageViewDuration,averageViewPercentage,"
                                               "subscribersGained,shares",
                                       sort="-views", maxResults=len(lote))
            filas += resp.get("rows") or []
    except Exception as e:
        texto = str(e).lower()
        if "accessnotconfigured" in texto or "has not been used" in texto or "is disabled" in texto:
            print("   ℹ️ Activa la 'YouTube Analytics API' en Google Cloud Console (mismo proyecto que client_secrets.json).")
        elif "insufficient" in texto or "scope" in texto or "forbidden" in texto:
            print("   ℹ️ Sin permiso de YouTube Analytics: ejecuta scripts/obtener_token.py otra vez y sube el\n"
                  "      token_youtube.pickle nuevo al repositorio para que el bot mida la retención.")
        else:
            print(f"   [!] No se pudo leer la retención: {str(e)[:160]}")
        return False

    cambiado = 0
    for vid, vistas, enganchadas, seg, pct, subs, compartidos in filas:
        if not pct:
            continue
        info = stats.setdefault(vid, {})
        info.update({"pct_visto": round(float(pct), 1), "seg_vistos": round(float(seg), 1), "ret_ts": ahora,
                     "subs": int(subs or 0), "compartidos": int(compartidos or 0)})
        if vistas and enganchadas is not None and float(vistas) >= 50:
            info["enganche"] = round(float(enganchadas) / float(vistas), 3)
        duracion = float(seg) / (float(pct) / 100.0)
        try:  # curva: qué parte de la audiencia sigue en cada 10 % del vídeo (>100 % = la gente lo repite)
            puntos = _consulta_analytics(servicio, metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio",
                                         filters=f"video=={vid}").get("rows") or []
            if puntos:
                def en(x):
                    return min(puntos, key=lambda r: abs(float(r[0]) - x))[1]
                info["curva"] = [round(float(en(x / 10)) * 100) for x in range(0, 11)]
                info["ret_3s"] = round(float(en(min(1.0, 3.0 / max(duracion, 3.0)))) * 100)
        except Exception:
            pass
        cambiado += 1
    for vid in ids:  # sin filas = YouTube aún no tiene datos: se vuelve a probar mañana
        stats.setdefault(vid, {}).setdefault("ret_ts", 0)
        if not any(f[0] == vid for f in filas):
            stats[vid]["ret_ts"] = ahora - 8 * 3600
    if cambiado:
        print(f"   ⏱️ Retención actualizada de {cambiado} vídeos.")
    return cambiado > 0
