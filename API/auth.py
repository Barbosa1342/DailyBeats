# auth.py
import json
import base64
import requests
import webbrowser
from flask import Flask, request
import threading
import time

#DRIVER_PATH = "/content/drive/MyDrive/RecomendaçãoMusicas/dailyBeats/assets/"
DRIVER_PATH = "./assets"

#from google.colab import drive
#drive.mount('/content/drive')

# configuracoes da API do spotify

# NAO MUDAR CLIENT ID E SECRET
CLIENT_ID = "bed5e648746246828078075c5eb2cbd3" #Gab
CLIENT_SECRET = "d423a2446d494011a56f5bacb3c9cc75" #Gab

# Adicionei a porta 5000 para ver se vai
REDIRECT_URI = "http://127.0.0.1:8080/callback"

TOKEN_FILE = f"{DRIVER_PATH}\\tokens.json"

# auxiliar

def save_tokens(data):
    with open(TOKEN_FILE, "w") as f:
        json.dump(data, f, indent=4)

def load_tokens():
    try:
        with open(TOKEN_FILE, "r") as f:
            return json.load(f)
    except:
        return None

def encode_auth():
    auth = f"{CLIENT_ID}:{CLIENT_SECRET}"
    return base64.b64encode(auth.encode()).decode()

# login

def login():
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": (
            "user-read-recently-played "
            "user-read-playback-state "
            "user-read-currently-playing "
            "user-library-read "
            "user-read-private "
            "user-top-read"
        ),
    }

    url = "https://accounts.spotify.com/authorize?" + "&".join(
        [f"{k}={v}" for k, v in params.items()]
    )

    print(f"\nAbrindo login do Spotify no navegador...")
    webbrowser.open(url)

# callback server

def start_callback_server():

    app = Flask(__name__)
    code_holder = {}

    @app.route("/callback")
    def callback():
        code = request.args.get("code")
        code_holder["code"] = code
        return "Autorizado! Você ja pode fechar esta aba."

    def run():
        app.run(port=8080, debug=False)

    thread = threading.Thread(target=run)
    thread.start()

    return code_holder

# token exchange

def get_tokens_from_code(code):
    url = "https://accounts.spotify.com/api/token"
    headers = {
        "Authorization": "Basic " + encode_auth(),
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
    }

    resp = requests.post(url, headers=headers, data=data).json()
    print(resp)
    save_tokens(resp)
    return resp["access_token"]

def refresh_access_token(refresh_token):
    url = "https://accounts.spotify.com/api/token"
    headers = {
        "Authorization": "Basic " + encode_auth(),
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }

    resp = requests.post(url, headers=headers, data=data).json()
    tokens = load_tokens()

    tokens["access_token"] = resp["access_token"]
    save_tokens(tokens)

    return resp["access_token"]

# main auth function


def get_access_token():
    tokens = load_tokens()

    # valida se ja foi autenticado
    # caso sim, enviar uma requisicao para gerar um novo token de autenticacao

    # o token de autenticacao dura pouco tempo
    # o token de refresh dura muito mais tempo
    # isso evita ter que logar toda hora
    if tokens:
        print("Token encontrado — renovando...")
        return refresh_access_token(tokens["refresh_token"])

    print("Nenhum token encontrado — iniciando login.")
    code_holder = start_callback_server()
    login()

    while "code" not in code_holder:
        time.sleep(0.3)

    print("Codigo recebido. Gerando tokens...")
    return get_tokens_from_code(code_holder["code"])
