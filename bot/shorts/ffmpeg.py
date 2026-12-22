"""Llamadas a FFmpeg (el binario de imageio-ffmpeg, igual en Windows y en GitHub Actions)."""

import subprocess
from functools import lru_cache

import numpy as np


@lru_cache(maxsize=1)
def ejecutable():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def ejecutar(*args, tiempo=120):
    """Lanza FFmpeg y devuelve stdout. Si falla, la excepción lleva el final de su mensaje de error."""
    p = subprocess.run([ejecutable(), "-v", "error", "-nostdin", "-y", *map(str, args)], capture_output=True, timeout=tiempo)
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg: {p.stderr.decode('utf-8', 'replace')[-300:]}")
    return p.stdout


def leer_audio(ruta, frecuencia):
    """Audio mono como float32."""
    crudo = ejecutar("-i", ruta, "-f", "f32le", "-ac", 1, "-ar", frecuencia, "-")
    return np.frombuffer(crudo, dtype=np.float32).copy()


class LectorVideo:
    """Fotogramas RGB de un vídeo, en orden. Al acabarse repite el último."""

    def __init__(self, ruta, ancho, alto):
        self.forma = (alto, ancho, 3)
        self.tamano = ancho * alto * 3
        self.ultimo = None
        self.proceso = subprocess.Popen([ejecutable(), "-v", "error", "-nostdin", "-i", ruta, "-f", "rawvideo",
                                         "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        bufsize=self.tamano)

    def siguiente(self):
        crudo = self.proceso.stdout.read(self.tamano)
        if len(crudo) == self.tamano:
            self.ultimo = np.frombuffer(crudo, dtype=np.uint8).reshape(self.forma)
        if self.ultimo is None:
            raise RuntimeError("El clip no tiene fotogramas.")
        return self.ultimo

    def cerrar(self):
        self.proceso.stdout.close()
        self.proceso.kill()
        self.proceso.wait()
