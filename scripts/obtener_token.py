"""Crea credenciales/token_youtube.pickle iniciando sesión en Google (se ejecuta en local, una vez).

Uso: python scripts/obtener_token.py
"""
import os
import pickle

from google_auth_oauthlib.flow import InstalledAppFlow

# scripts/ -> raíz del proyecto
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

RUTA_CLIENT_SECRETS = os.path.join("credenciales", "client_secrets.json")
RUTA_TOKEN = os.path.join("credenciales", "token_youtube.pickle")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # para que el bot lea las visitas y aprenda qué funciona
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # para medir la retención (qué % del vídeo ve la gente)
]

print("Abriendo el navegador para iniciar sesión...")

flow = InstalledAppFlow.from_client_secrets_file(RUTA_CLIENT_SECRETS, SCOPES)
credentials = flow.run_local_server(port=0, prompt="consent")

with open(RUTA_TOKEN, "wb") as f:
    pickle.dump(credentials, f)

print(f"✅ ARCHIVO '{RUTA_TOKEN}' CREADO CON ÉXITO.")
print("Ahora súbelo al repositorio para que lo use GitHub Actions:")
print(f'   git add {RUTA_TOKEN} && git commit -m "Nuevo token de YouTube" && git push')
