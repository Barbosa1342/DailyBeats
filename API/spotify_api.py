# spotify_api.py
import requests
from datetime import datetime
import pytz
from reccobeats_api import get_reccobeats_features
from auth import get_access_token

def api_get(endpoint, params=None):
    token = get_access_token()

    headers = {"Authorization": f"Bearer {token}"}
    url = f"https://api.spotify.com/v1/{endpoint}"
    resp = requests.get(url, headers=headers, params=params)
    return resp.json()

# artist genres
# com a lista de tracks do historico
# enviamos uma requisicao para todas as track
# coletando informacoes adicionais
def get_artists_genres(artist_ids):
    if not artist_ids:
        return {}

    # 50 eh o limite
    # mas o limite do historico tambem eh 50
    artist_ids = list(set(artist_ids))[:50]
    params = {"ids": ",".join(artist_ids)}

    data = api_get("artists", params=params)

    genres = {}
    for a in data.get("artists", []):
        genres[a["id"]] = a.get("genres", [])
    return genres


# usando o timestamp (played at), criamos a categoria de tempo
def get_time_period(timestamp):
    # Spotify entrega em UTC
    dt_utc = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))

    # converte para horário do Brasil
    tz = pytz.timezone("America/Sao_Paulo")
    dt_local = dt_utc.astimezone(tz)
    hour = dt_local.hour

    if 0 <= hour < 6:
        return "madrugada"
    elif 6 <= hour < 12:
        return "manha"
    elif 12 <= hour < 18:
        return "tarde"
    else:
        return "noite"


# coleta o historico
# faz um select nos itens, para remover dados inuteis
# puxa outras informacoes
def get_recently_played(limit=50, select=None):
    params = {"limit": limit}
    data = api_get("me/player/recently-played", params=params)

    if not select:
        return data

    # id da track e do artista
    # tracks nao possuem genero (musical), apenas o artista
    track_ids = []
    artist_ids = []

    for item in data.get("items", []):
        track = item["track"]
        track_ids.append(track["id"])
        artist_ids.extend(a["id"] for a in track["artists"])

    artist_genres = get_artists_genres(artist_ids)
    audio_features = get_reccobeats_features(track_ids)
    # select
    result = []

    for item in data.get("items", []):
        track = item["track"]
        track_id = track["id"]
        main_artist_id = track["artists"][0]["id"]

        row = {}

        if "id" in select:
            row["id"] = track_id

        if "name" in select:
            row["name"] = track["name"]

        if "artists" in select:
            row["artists"] = [{
                "name": a.get("name"),
                "id": a.get("id")
            } for a in track.get("artists", [])]

        if "played_at" in select:
            row["played_at"] = item.get("played_at")

        if "period" in select:
            row["period"] = get_time_period(item["played_at"])

        if "duration_ms" in select:
            row["duration_ms"] = track["duration_ms"]

        if "genres" in select:
            row["genres"] = artist_genres.get(main_artist_id, [])

        if "audio_features" in select:
            row["audio_features"] = audio_features.get(track_id, {})


        result.append(row)

    return result
