import requests
import json
import os

DRIVER_PATH = "assets"

RECCO_URL = "https://api.reccobeats.com/v1/audio-features"
CACHE_FILE = f"{DRIVER_PATH}\\features_cache.json"

# audio features
# com a lista de tracks do historico
# enviamos uma requisicao para todas as track
# coletando informacoes adicionais

# O spotify depreciou essa parte da API
# entao estamos usando a ReccoBeats API

def load_cache():
    if not os.path.exists(CACHE_FILE):
        return {}
    try:
        with open(CACHE_FILE, "r") as f:
            return json.load(f)
    except:
        return {}


def save_cache(cache):
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=4)


# request reccobeats
def fetch_reccobeats_features(track_ids):
    # uma requisicao para varios IDs de uma vez.
    # parece que o limite eh 40 por vez

    params = {
        "ids": ",".join(track_ids)
    }

    # ele nao tem autenticacao, entao eh so mandar
    resp = requests.get(RECCO_URL, params=params, headers={"Accept": "application/json"})
    data = resp.json()

    features = {}

    # a resposta vem dentro de "content"
    for item in data.get("content", []):
        # o ID que vem com ele eh do ReccoBeats
        # temos que extrair o ID do spotify a partir do href

        href = item["href"]  # ex: https://open.spotify.com/track/0CRXtwD...
        spotify_id = href.split("/")[-1]

        features[spotify_id] = {
            "acousticness": item.get("acousticness"),
            "danceability": item.get("danceability"),
            "energy": item.get("energy"),
            "instrumentalness": item.get("instrumentalness"),
            "key": item.get("key"),
            "liveness": item.get("liveness"),
            "loudness": item.get("loudness"),
            "mode": item.get("mode"),
            "speechiness": item.get("speechiness"),
            "tempo": item.get("tempo"),      # bpm
            "valence": item.get("valence"),
        }

    return features


def get_reccobeats_features(track_ids):
    # minimizando requisicao
    # vamos requisitar apenas as que ainda nao estao no cache
    cache = load_cache()
    missing = [tid for tid in track_ids if tid not in cache]

    # se nenhuma track estiver faltando, devolve o cache
    if not missing:
        return {tid: cache[tid] for tid in track_ids}

    print(f"Consultando ReccoBeats para {len(missing)} músicas novas...")

    # consulta ReccoBeats
    fetched = fetch_reccobeats_features(missing)

    # atualiza cache
    cache.update(fetched)
    save_cache(cache)

    # retorna somente os IDs pedidos
    return {tid: cache.get(tid) for tid in track_ids}
