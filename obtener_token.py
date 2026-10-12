import os
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

print("Abriendo el navegador para iniciar sesión...")

flow = InstalledAppFlow.from_client_secrets_file("client_secrets.json", SCOPES)
credentials = flow.run_local_server(port=0)

with open("token_youtube.pickle", "wb") as f:
    pickle.dump(credentials, f)

print("✅ ARCHIVO 'token_youtube.pickle' CREADO CON ÉXITO.")
print("Ya puedes subirlo a GitHub.")