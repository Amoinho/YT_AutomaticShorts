import os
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

print("✅ ARCHIVO 'token_youtube.pickle' CREADO CON ÉXITO.")
print("Ahora súbelo al repositorio para que lo use GitHub Actions:")
print('   git add token_youtube.pickle && git commit -m "Nuevo token de YouTube" && git push')
