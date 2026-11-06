import os
import base64
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow

os.chdir(os.path.dirname(os.path.abspath(__file__)))

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",  # para que el bot lea las visitas y aprenda qué funciona
    "https://www.googleapis.com/auth/yt-analytics.readonly",  # para medir la retención (qué % del vídeo ve la gente)
]

print("Abriendo el navegador para iniciar sesión...")

flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
credentials = flow.run_local_server(port=0, prompt="consent")

with open("token_youtube.pickle", "wb") as f:
    pickle.dump(credentials, f)

with open("token_youtube.pickle", "rb") as f:
    token_b64 = base64.b64encode(f.read()).decode("ascii")
with open("token_youtube_b64.txt", "w", encoding="ascii") as f:
    f.write(token_b64)

print("✅ ARCHIVO 'token_youtube.pickle' CREADO CON ÉXITO.")
print("Opción recomendada: copia el contenido de token_youtube_b64.txt en un secret de GitHub")
print("llamado YOUTUBE_TOKEN_B64 (Settings > Secrets and variables > Actions) y borra el .txt.")
print("Opción rápida: sube token_youtube.pickle al repositorio como hasta ahora.")
