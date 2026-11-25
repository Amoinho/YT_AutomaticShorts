# -*- coding: utf-8 -*-
"""Montaje completo del Short: voces, imágenes, subtítulos, efectos, música y render final."""

import logging
import asyncio
import os
import re
import time
from datetime import datetime

from moviepy import AudioFileClip, CompositeAudioClip, CompositeVideoClip, concatenate_videoclips, ImageClip, vfx

from bot.catalogo.consultas import tematica_de
from bot.config import (
    ALTO, ANCHO, DIR_VIDEOS, DURACION_ROTULO, FPS, FUNDIDO_ROTULO, MAX_IMAGENES_ESCENA, MOSTRAR_ROTULO, rng,
    SEG_POR_IMAGEN, Y_ROTULO,
)
from bot.media.imagenes import buscar_imagen_dinamica, generar_imagen_emergencia, generar_imagen_ia, reutilizar_imagen
from bot.media.musica import clasificar_sfx, efecto_para_escena, preparar_musica
from bot.media.voz import (
    calcular_tiempos_subtitulos, cargar_voz, envolvente_voz, generar_voz_con_tiempos, limpiar_texto_para_voz,
    velocidad_escena,
)
from bot.utils import normalizar_texto
from bot.video.efectos import (
    aplicar_golpes, crear_clip_lineas, crear_clip_pop, crear_clip_visual, crear_insignia_serie, crear_onomatopeya,
    DUR_LINEAS, DUR_ONOMATOPEYA, filtrar_golpes, GOLPES, INSIGNIA_POS, ONOMATOPEYAS, PALABRAS_ONOMATOPEYA,
    PALABRAS_ONOMATOPEYA_JUEGOS, PROB_ONOMATOPEYA, repartir_cortes, ZONA_ONOMATOPEYA,
)
from bot.video.mascota import crear_clip_mascota, MASCOTA
from bot.video.subtitulos import (
    crear_clip_subtitulo, crear_rotulo, crear_subtitulo_rich_text, dividir_en_chunks_dinamicos, KARAOKE,
    palabras_subtitulo, tiempos_palabras,
)

log = logging.getLogger(__name__)


async def montar_video(datos):
    t0 = time.time()
    personaje, escenas = datos["personaje"], datos["escenas"]
    tematica = datos.get("tematica") or tematica_de(personaje)

    log.info("Generando las voces (en paralelo)...")
    rutas_audio = [f"cache/audio_{i}.mp3" for i in range(len(escenas))]
    marcas_todas = await asyncio.gather(*[
        generar_voz_con_tiempos(limpiar_texto_para_voz(e["texto"]), ruta, velocidad_escena(i, len(escenas)))
        for i, (e, ruta) in enumerate(zip(escenas, rutas_audio))
    ])

    rotulo = crear_rotulo(datos.get("titulo_pantalla"), personaje) if MOSTRAR_ROTULO else None
    insignia = crear_insignia_serie(datos["serie"], datos["episodio"]) if datos.get("serie") else None
    impactos, whooshes = clasificar_sfx()
    clips, hashes_usados, urls_usadas, imagenes_buenas = [], set(), set(), []
    parpadeos, t_parpadeo = [], rng.uniform(1.5, 3.0)   # la mascota parpadea cada 2,4-5 s (tiempo de todo el vídeo)
    while t_parpadeo < 300:
        parpadeos.append(t_parpadeo)
        t_parpadeo += rng.uniform(2.4, 5.0)
    t_global = 0.0

    for i, escena in enumerate(escenas):
        es_apertura = i == 0
        es_ultima = i == len(escenas) - 1
        log.info(f"Escena {i + 1}/{len(escenas)}")
        voz, duracion, inicio_voz = cargar_voz(rutas_audio[i], marcas_todas[i], ultima=es_ultima)

        chunks = dividir_en_chunks_dinamicos(escena["texto"])
        tiempos = calcular_tiempos_subtitulos(chunks, marcas_todas[i], duracion)

        # Una imagen cada ~SEG_POR_IMAGEN. Las 2 primeras son obligatorias (búsqueda → IA → reutilizar);
        # las extra solo si la búsqueda encuentra algo nuevo: si no, ese tramo se funde con el anterior.
        consultas = escena["imagenes"]
        n_imgs = max(2, min(MAX_IMAGENES_ESCENA, round(duracion / SEG_POR_IMAGEN)))
        rutas_imgs = []
        for j in range(n_imgs):
            consulta = consultas[j % len(consultas)]
            ruta = f"cache/imagen_{i}_{j + 1}.jpg"
            ok = await buscar_imagen_dinamica(personaje, consulta, ruta, hashes_usados, urls_usadas, es_apertura, tematica)
            if j >= 2:
                if ok:
                    imagenes_buenas.append(ruta)
                    rutas_imgs.append(ruta)
                continue
            if not ok:
                ok = await generar_imagen_ia(personaje, consulta, ruta, hashes_usados, tematica)
            if ok:
                imagenes_buenas.append(ruta)
            elif not reutilizar_imagen(imagenes_buenas, ruta):
                generar_imagen_emergencia(personaje, ruta)
            rutas_imgs.append(ruta)

        tramos = repartir_cortes(duracion, len(rutas_imgs), [t for t, _ in tiempos])
        log.debug(f"{len(tramos)} imágenes: cortes en {', '.join(f'{a:.1f}s' for a, _ in tramos[1:]) or '-'}")
        fondo = CompositeVideoClip([
            crear_clip_visual(ruta, b - a, aplicar_trans=(k == 0),
                              movimiento="zoom_in" if (es_apertura and k == 0) else None).with_start(a)
            for k, (ruta, (a, b)) in enumerate(zip(rutas_imgs, tramos))
        ], size=(ANCHO, ALTO), bg_color=(0, 0, 0)).with_duration(duracion)
        pos_y = 380 if es_apertura else 730
        subtitulos, golpes = [], []
        for n, (chunk, (t_inicio, t_dur)) in enumerate(zip(chunks, tiempos)):
            palabras = palabras_subtitulo(chunk)
            inicios = tiempos_palabras(palabras, t_inicio, t_dur, marcas_todas[i])
            if KARAOKE and palabras:
                estados = [(crear_subtitulo_rich_text(chunk, f"{i}_{n}_{k}", es_apertura, activa=k), inicio - t_inicio)
                           for k, inicio in enumerate(inicios)]
            else:
                estados = crear_subtitulo_rich_text(chunk, f"{i}_{n}", es_apertura)
            subtitulos.append(crear_clip_subtitulo(estados, t_dur).with_start(t_inicio).with_position(("center", pos_y)))
            golpes += [t for p, t in zip(palabras, inicios) if "*" in p]

        golpes = filtrar_golpes(golpes, duracion, es_apertura) if GOLPES else []
        if golpes:
            fondo = aplicar_golpes(fondo, golpes)
            log.debug(f"Golpes en: {', '.join(f'{g:.1f}s' for g in golpes)}")

        # Los golpes solo mueven el fondo: subtítulos y rótulo quedan quietos y se leen bien
        elementos = [fondo]
        if rotulo and es_apertura:
            dur_rotulo = min(duracion, DURACION_ROTULO)
            elementos.append(ImageClip(rotulo).with_duration(dur_rotulo).with_position((0, Y_ROTULO))
                             .with_effects([vfx.CrossFadeOut(min(FUNDIDO_ROTULO, dur_rotulo / 2))]))

        if ONOMATOPEYAS and golpes and not (es_apertura or es_ultima) and rng.random() < PROB_ONOMATOPEYA:
            g = golpes[0]
            dur_ono = min(DUR_ONOMATOPEYA, duracion - g)
            if dur_ono > 0.3:
                palabras_ono = PALABRAS_ONOMATOPEYA_JUEGOS if tematica == "videojuegos" else PALABRAS_ONOMATOPEYA
                texto_ono = rng.choice(palabras_ono)
                clip_ono = crear_clip_pop(crear_onomatopeya(texto_ono, f"cache/onomatopeya_{i}.png"), dur_ono)
                cx = rng.uniform(ZONA_ONOMATOPEYA[0], ZONA_ONOMATOPEYA[1])
                cy = rng.uniform(ZONA_ONOMATOPEYA[2], ZONA_ONOMATOPEYA[3])
                elementos.append(crear_clip_lineas(min(DUR_LINEAS, dur_ono)).with_start(g))
                elementos.append(clip_ono.with_start(g).with_position((int(cx - clip_ono.w / 2), int(cy - clip_ono.h / 2))))
                log.debug(f"{texto_ono} en {g:.1f}s")

        if MASCOTA and not es_apertura:  # entra al acabar el gancho
            envolvente = envolvente_voz(rutas_audio[i], inicio_voz, duracion)
            mascota = crear_clip_mascota(duracion, envolvente, golpes, t_global, parpadeos,
                                         entrada=(i == 1), final=es_ultima)
            if mascota is not None:
                elementos.append(mascota)

        if insignia and not es_apertura:  # la serie aparece con la mascota y se queda hasta el final
            clip_insignia = (crear_clip_pop(insignia, duracion, dur_salida=0) if i == 1
                             else ImageClip(insignia).with_duration(duracion))
            elementos.append(clip_insignia.with_position(INSIGNIA_POS))

        elementos += subtitulos

        audios = [voz]
        sfx = efecto_para_escena(i, duracion, impactos, whooshes)
        if sfx is not None:
            audios.append(sfx)
        for g in golpes:  # golpe de sonido flojito, sincronizado con el visual
            if impactos:
                try:
                    golpe = AudioFileClip(rng.choice(impactos))
                    audios.append(golpe.subclipped(0, min(0.4, golpe.duration)).with_volume_scaled(0.14).with_start(g))
                except Exception:
                    pass

        # bg_color opaco: sin máscaras intermedias, el render va varias veces más rápido
        clips.append(CompositeVideoClip(elementos, size=(ANCHO, ALTO), bg_color=(0, 0, 0))
                     .with_duration(duracion)
                     .with_audio(CompositeAudioClip(audios).with_duration(duracion)))
        t_global += duracion

    log.info("Ensamblando el vídeo...")
    video = concatenate_videoclips(clips, method="chain")
    musica, credito = preparar_musica(video.duration)
    if musica is not None:
        video = video.with_audio(CompositeAudioClip([video.audio, musica]).with_duration(video.duration))
    try:  # que el golpe inicial + voz + música nunca saturen (margen extra: el AAC sube un poco los picos)
        pico = video.audio.max_volume(chunksize=2000)
        if pico > 0.85:
            video = video.with_audio(video.audio.with_volume_scaled(0.85 / pico))
    except Exception as e:
        log.warning(f"No se pudo medir el volumen final: {e}")

    slug = re.sub(r"[^A-Za-z0-9]+", "_", normalizar_texto(personaje)).strip("_") or "short"
    ruta_final = f"{DIR_VIDEOS}/{slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
    log.info(f"Renderizando ({video.duration:.1f} s de vídeo)...")
    t_render = time.time()
    video.write_videofile(ruta_final, fps=FPS, codec="libx264", audio_codec="aac", preset="veryfast",
                          threads=os.cpu_count() or 2, ffmpeg_params=["-crf", "20"])
    log.info(f"Render: {time.time() - t_render:.0f} s")
    try:
        video.close()
    except Exception:
        pass
    log.info(f"Vídeo montado en {time.time() - t0:.0f} s: {ruta_final}")
    return ruta_final, credito
