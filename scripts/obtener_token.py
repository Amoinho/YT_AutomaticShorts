"""Crea credenciales/token_youtube.json iniciando sesión en Google (se ejecuta en local, una vez).

Uso: python scripts/obtener_token.py            inicia sesión en el navegador
     python scripts/obtener_token.py --convertir  pasa el token_youtube.pickle antiguo a JSON sin iniciar sesión

Después, copia el contenido de credenciales/token_youtube.json en el Secret YOUTUBE_TOKEN de GitHub.
"""
import os
import sys

# scripts/ -> raíz del proyecto
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
os.chdir(RAIZ)

from bot.config import RUTA_CLIENT_SECRETS, RUTA_TOKEN_YOUTUBE, SCOPES_YOUTUBE  # noqa: E402

RUTA_PICKLE_ANTIGUO = os.path.join("credenciales", "token_youtube.pickle")

if "--convertir" in sys.argv:
    import pickle  # solo para leer el token antiguo, que creaste tú
    with open(RUTA_PICKLE_ANTIGUO, "rb") as f:
        credentials = pickle.load(f)
else:
    from google_auth_oauthlib.flow import InstalledAppFlow
    print("Abriendo el navegador para iniciar sesión...")
    flow = InstalledAppFlow.from_client_secrets_file(RUTA_CLIENT_SECRETS, SCOPES_YOUTUBE)
    credentials = flow.run_local_server(port=0, prompt="consent")

with open(RUTA_TOKEN_YOUTUBE, "w", encoding="utf-8") as f:
    f.write(credentials.to_json())

print(f"Token guardado en {RUTA_TOKEN_YOUTUBE}.")
print("Copia su contenido en GitHub > Settings > Secrets and variables > Actions > YOUTUBE_TOKEN.")
print("No lo subas al repositorio: credenciales/ está en .gitignore.")
