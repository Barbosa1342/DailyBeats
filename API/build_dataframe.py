import os
import json
import pandas as pd
import numpy as np
from sklearn.preprocessing import MinMaxScaler
from sklearn.decomposition import PCA
from sentence_transformers import SentenceTransformer

from update_history import HISTORY_PATH
from reccobeats_api import fetch_reccobeats_features
from spotify_api import api_get, get_artists_genres

DRIVER_PATH = "assets"


HEADERS = {"Accept": "application/json"}

CACHE_FILE = f"{DRIVER_PATH}\\genre_embeddings.json"
DATASET_FILE = f"{DRIVER_PATH}\\clean_history.csv"
NEW_TRACKS_PATH = f"{DRIVER_PATH}\\new_tracks.json"

AUDIO_FEATURES = [
    "acousticness",
    "danceability",
    "energy",
    "instrumentalness",
    "key",
    "liveness",
    "loudness",
    "mode",
    "speechiness",
    "tempo",
    "valence"
]

# modelo para gerar os genre embedding
MODEL = SentenceTransformer("sentence-transformers/all-mpnet-base-v2")

def load_genre_cache():
    if not os.path.exists(CACHE_FILE):
            return {}
    try:
        with open(CACHE_FILE, "r") as f:
            return json.load(f)
    except:
        return {}

def save_genre_cache(cache):
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f)

def load_history(path=HISTORY_PATH):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def encode_genres(genres):
    # retorna um vetor 384-d por genero
    return MODEL.encode(genres, show_progress_bar=False).tolist()

def reduce_embeddings(emb_map, n_components=10):
    # reduz todos embeddings para dimensões menores (bom p/ KMeans).
    keys = list(emb_map.keys())
    mat = np.array([emb_map[k] for k in keys])

    pca = PCA(n_components=n_components)
    mat_reduced = pca.fit_transform(mat)

    return {keys[i]: mat_reduced[i].tolist() for i in range(len(keys))}

def get_genre_embeddings(genres):
    # carregar cache existente
    cache = load_genre_cache()

    # filtrar somente generos que ainda nao foram buscados
    missing = [g for g in genres if g not in cache]


    # requisita se algum genero estiver faltando
    # devido ao processo de reducao de dimensoes com PCA
    # precisamos recalcular tudo
    if missing:
        #print(f"Gerando embeddings para {len(missing)} generos")
        base_embeddings = encode_genres(genres)

        raw_cache = {}
        # adicionar ao cache (temporário)
        for g, emb in zip(genres, base_embeddings):
            raw_cache[g] = emb

        # reduzir tudo para dimensões menores
        print("Reduzindo embeddings com PCA (10 dims)...")
        reduced = reduce_embeddings(raw_cache, n_components=10)

        # salvar reduzidos
        save_genre_cache(reduced)

        return reduced

    return cache

def build_dataframe(history):
    all_genres = set()

    # filtrando generos das tracks
    for track in history:
        for g in track.get("genres", []):
            all_genres.add(g.lower())

    all_genres = list(all_genres)

    embeddings = get_genre_embeddings(all_genres)

    # dataframe
    rows = []

    for track in history:
        # cache esta lower() para garantir que nao tem duplicata
        # entao temos que buscar com lower() tambem
        g_list = [g.lower() for g in track.get("genres", [])]

        # media dos embeddings, caso a musica tenha multiplos generos
        if g_list:
            emb_list = [embeddings[g] for g in g_list if g in embeddings]
            genre_emb = list(pd.DataFrame(emb_list).mean(axis=0))
        else:
            genre_emb = None

        row = {
            "id": track["id"],
            "name": track["name"],
            "played_at": track.get("played_at"),
            "period": track.get("period"),
            "duration_ms": track.get("duration_ms"),
        }

        # inserir dimensões do embedding
        if genre_emb is not None:
            for i, v in enumerate(genre_emb):
                row[f"genre_emb_{i}"] = v
        else:
            for i in range(10):
                row[f"genre_emb_{i}"] = None

        # adiciona cada feature no DF
        af = track.get("audio_features", {})

        for key in AUDIO_FEATURES:
            if af:
                row["af_" + key] = af.get(key)
            else:
                row["af_" + key] = None

        rows.append(row)

    return pd.DataFrame(rows)

def normalize_features(df, new_track = False):
    # features da musica
    af_cols  = [c for c in df.columns if c.startswith("af_")]
    # embedding de genero
    emb_cols = [c for c in df.columns if c.startswith("genre_emb_")]

    # combina features
    feature_cols = af_cols + emb_cols

    df_norm = df.copy()

    df_norm["name"] = (
        df_norm["name"]
        .astype(str)
        .str.replace(r"[^a-zA-Z0-9\s_-]", "", regex=True)
        .str.strip()
    )

    if not new_track:
        df_norm["played_at"] = pd.to_datetime(df_norm["played_at"], errors="coerce").dt.date

    df_norm[feature_cols] = df_norm[feature_cols].astype(float)  # converte Nones → NaN

    # remover qualquer musica que tenha NaN nas colunas
    df_norm = df_norm.dropna(subset=feature_cols)

    scaler = MinMaxScaler()
    df_norm[af_cols] = scaler.fit_transform(df_norm[af_cols])

    df_norm[feature_cols] = df_norm[feature_cols].round(3)

    return df_norm

def save_clean(df, path=DATASET_FILE):
    df.to_csv(path, index=False, encoding="utf-8", sep=",")
    print(f"Arquivo salvo em {path}")

def collect_new_tracks(history):
    new_tracks = []
    seen = set()

    # artistas conhecidos
    artist_ids = []
    for t in history:
        for art in t["artists"]:
            if art["id"]:
                artist_ids.append(art["id"])

    artist_ids = list(set(artist_ids))

    # top tracks de artistas
    for aid in artist_ids:
        data = api_get(f"artists/{aid}/top-tracks", {"market": "US"})
        for t in data.get("tracks", []):
            if t["id"] not in seen:
                new_tracks.append(t)
                seen.add(t["id"])

    # artistas relacionados
    for aid in artist_ids:
        data = api_get(f"artists/{aid}/related-artists")
        for artist in data.get("artists", []):
            rid = artist["id"]
            # top-tracks do artista relacionado
            tops = api_get(f"artists/{rid}/top-tracks", {"market": "US"})
            for t in tops.get("tracks", []):
                if t["id"] not in seen:
                    new_tracks.append(t)
                    seen.add(t["id"])

    # buscar playlists dos gêneros do usuário
    genres = list({g for t in history for g in t.get("genres", [])})

    for g in genres[:10]:
        data = api_get("search", {"type": "playlist", "q": f"genre:{g}", "limit": 3})

        playlists = data.get("playlists")
        if not playlists:
            # Nada encontrado ou retorno inesperado
            continue

        items = playlists.get("items")
        if not items:
            continue

        for item in items:
            try:
                pid = item.get("id")
            except:
                continue

            if not pid:
                continue

            tracks = api_get(f"playlists/{pid}/tracks")
            for tr in tracks.get("items", []):
                t = tr.get("track")

                if (t == None):
                    continue
                elif (t["id"] == None):
                    continue

                if t and t["id"] not in seen:
                    new_tracks.append(t)
                    seen.add(t["id"])

    track_ids = []
    all_artist_ids = []
    for track in new_tracks:
        track_ids.append(track["id"])
        for art in track["artists"]:
            if art.get("id"):
                all_artist_ids.append(art["id"])

    artist_genres = get_artists_genres(artist_ids)

    all_genres = set()
    for artist_id, genres in artist_genres.items():
        for g in genres:
            all_genres.add(g.lower())

    all_genres = list(all_genres)

    embeddings = get_genre_embeddings(all_genres)

    # audio-features via Recco
    reccobeats_af = {}
    for i in range(0, len(track_ids), 40):
        batch = track_ids[i : i + 40]
        batch_features = fetch_reccobeats_features(batch)
        reccobeats_af.update(batch_features)

    rows = []
    for track in new_tracks:
        g_list = []
        for art in track["artists"]:
            aid = art.get("id")
            if aid and aid in artist_genres:
                g_list.extend(artist_genres[aid])

        g_list = list(set(g.lower() for g in g_list))

        # media dos embeddings, caso a musica tenha multiplos generos
        if g_list:
            emb_list = [embeddings[g] for g in g_list if g in embeddings]
            genre_emb = list(pd.DataFrame(emb_list).mean(axis=0))
        else:
            genre_emb = None

        row = {
            "id": track["id"],
            "name": track["name"],
            "artists": [{
                "name": a.get("name"),
                "id": a.get("id")
            } for a in track.get("artists", [])],
            "duration_ms": track.get("duration_ms"),
        }

        # inserir dimensões do embedding
        if genre_emb is not None:
            for i, v in enumerate(genre_emb):
                row[f"genre_emb_{i}"] = v
        else:
            for i in range(10):
                row[f"genre_emb_{i}"] = None

        # adiciona cada feature no DF
        af = reccobeats_af.get(track["id"], {})

        for key in AUDIO_FEATURES:
            if af:
                row["af_" + key] = af.get(key)
            else:
                row["af_" + key] = None

        rows.append(row)

    df = pd.DataFrame(rows)
    df_norm = normalize_features(df, True)
    df_norm.to_csv(NEW_TRACKS_PATH, index=False, encoding="utf-8")
    print(f"{len(df_norm)} musicas novas foram salvas")



history = load_history()
df = build_dataframe(history)
df_norm = normalize_features(df)
save_clean(df_norm)
print(df_norm.head())

collect_new_tracks(history)
