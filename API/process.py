from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.metrics.pairwise import euclidean_distances
import numpy as np
import pandas as pd

DRIVER_PATH = "assets"
DATASET_FILE = f"{DRIVER_PATH}\\clean_history.csv"
NEW_TRACKS_PATH = f"{DRIVER_PATH}\\new_tracks.json"

df = pd.read_csv(DATASET_FILE, sep=",")

def subset_manha(df):
    return df[df["period"] == "manha"].copy()

def subset_tarde(df):
    return df[df["period"] == "tarde"].copy()

def subset_noite(df):
    return df[df["period"] == "noite"].copy()

'''
- Calcular quanto tempo no periodo foi escutado
(ex: na parte da manha eu escuto uma media de 1h)

- Com base na porcentagem de cada cluster, recomendar musicas até compor esse tempo total
(ex: com 1h, e as porcentagens abaixo, o cluster 0 representaria cerca de 25 minutos)

Cluster 0 representa 42.5% das músicas tocadas pelo usuário
'''

def run_kmeans(df, k):
    # Selecionar colunas relevantes
    feature_cols = [c for c in df.columns if c.startswith("af_")] + \
                   [c for c in df.columns if c.startswith("genre_emb_")]

    # Extrair matriz numerica
    X = df[feature_cols].astype(float).values

    kmeans_model = KMeans(
        n_clusters=k,
        n_init="auto",
        random_state=42
    )

    # Aplicar KMeans
    clusters = kmeans_model.fit_predict(X)

    # Salvar resultado no DF
    df = df.copy()
    df["cluster"] = clusters

    return df, kmeans_model

def classify_new_tracks(new_tracks, kmeans_model):
    feature_cols = [c for c in new_tracks.columns if c.startswith("af_")] + \
                   [c for c in new_tracks.columns if c.startswith("genre_emb_")]

    X = new_tracks[feature_cols].astype(float).values

    clusters = kmeans_model.predict(X)
    new_tracks = new_tracks.copy()
    new_tracks["cluster"] = clusters

    return new_tracks

def select_track(classified_df, target_times):
    recommendations = []

    for cluster, target_time in target_times.items():
        cluster_df = classified_df[classified_df["cluster"] == cluster]

        if cluster_df.empty:
            continue

        # embaralhar para ficarem aleatorias
        pool = cluster_df.sample(frac=1).reset_index(drop=True)

        total = 0
        selected = []

        for _, row in pool.iterrows():
            dur = row["duration_ms"]
            if total + dur > target_time:
                break
            selected.append(row)
            total += dur

        recommendations.extend(selected)

    return pd.DataFrame(recommendations)


def calc_time(clustered_df, decay):
    daily = clustered_df.groupby(["played_at", "period"])["duration_ms"].sum().reset_index()
    daily = daily.sort_values(by="played_at", ascending=False)
    daily = daily[:7]
    daily["idx"] = daily.groupby("period").cumcount()
    daily["weight"] = 1 - (daily["idx"] * decay)
    daily["weight"] = daily["weight"].clip(lower=0.2)
    #print(daily.head())

    mean_time_period = (daily["duration_ms"] * daily["weight"]).sum() / daily["weight"].sum()

    total = len(clustered_df)
    counts = clustered_df["cluster"].value_counts()
    percentages = (counts / total)
    #print(percentages)

    return {c: (mean_time_period * pct).round(3) for c, pct in percentages.items()}


def recommend_new(period, k=3):
    if (period == "manha"):
        df_period = subset_manha(df)
    elif (period == "tarde"):
        df_period = subset_tarde(df)
    elif (period == "noite"):
        df_period = subset_noite(df)

    clustered_df, kmeans_model = run_kmeans(df_period, k)

    time = calc_time(clustered_df, 0.1)
    # {1: np.float64(1043789.51), 2: np.float64(604299.19), 0: np.float64(274681.45)}

    new_tracks = pd.read_csv(NEW_TRACKS_PATH, sep=",")
    new_clustered_df = classify_new_tracks(new_tracks, kmeans_model)
    recommended_df = select_track(new_clustered_df, time)

    return recommended_df, clustered_df, time

def pretty_print_recommendations(df, time):
    for cluster, time in time.items():
        print(f"Cluster {cluster}: {time} ms")

    if df.empty:
        print("Nenhuma recomendação gerada.")
        return

    # limitar tamanho para caber no terminal
    def fix(text, n=28):
        text = str(text)
        return text[:n-3] + "..." if len(text) > n else text

    print("\n### Recomendações Finais ###\n")
    print(f"{'NOME DA MÚSICA':28}  {'ARTISTA':28}  {'CLUSTER':7}")

    print("-" * 70)

    for _, row in df.iterrows():
        print(
            f"{fix(row['name']):28}  "
            f"{fix(row.get('artists', 'N/A')):28}  "
            f"{str(row['cluster']):7}"
        )

    print("-" * 70)
    print(f"\nTotal: {len(df)} músicas recomendadas\n")

def cluster_metrics(df):
    '''
    Estas não dependem de recomendações, mas te dizem se o cluster faz sentido:

    (a) Silhouette Score

    Quanto mais próximo de 1, melhor separado estão os clusters.
    '''
    feats = [c for c in df.columns if c.startswith("af_") or c.startswith("genre_emb_")]
    X = df[feats].values
    labels = df["cluster"].values

    sil = silhouette_score(X, labels)
    return {"silhouette": sil}

def recommendation_diversity(df):
    '''
    Diversidade das recomendações
    Boa recomendação evita músicas todas iguais.
    Medimos a média da distância entre recomendações
    '''

    feats = [c for c in df.columns if c.startswith("af_") or c.startswith("genre_emb_")]
    X = df[feats].values

    if len(X) < 2:
        return 0

    dist = euclidean_distances(X)
    upper = dist[np.triu_indices_from(dist, k=1)]
    return upper.mean()

def cluster_distribution_score(recommended_df, target_times):
    '''
    Distribuição de clusters recomendados
    estimamos tempos por cluster (target_time).
    avalia se a distribuição final está coerente.
    '''
    total = sum(target_times.values())
    target_pct = {c: t/total for c, t in target_times.items()}

    rec_counts = recommended_df["cluster"].value_counts(normalize=True).to_dict()

    # diferença absoluta média
    diffs = []
    for c in target_pct:
        diffs.append(abs(rec_counts.get(c, 0) - target_pct[c]))

    return 1 - sum(diffs)/len(diffs)   # mais perto de 1 = melhor

def novelty_score(recommended_df, history_df):
    # Quanto mais distante do histórico, mais "novas" são as músicas.
    feats = [c for c in history_df.columns if c.startswith("af_") or c.startswith("genre_emb_")]
    H = history_df[feats].values
    R = recommended_df[feats].values

    dist = euclidean_distances(R, H)
    return dist.mean()   # quanto maior, mais novidade

def time_accuracy(df, target_times):
    '''
    Métricas gerais
    Tempo total recomendado (deveria bater a meta)
    '''
    total_target = sum(target_times.values())
    total_real = df["duration_ms"].sum()
    return total_real / total_target

def evaluate_recommendations(final_recommendations, clustered_df, target_times):
    metrics = {}

    # cluster
    metrics.update(cluster_metrics(clustered_df))

    # recomendação
    metrics["diversidade"] = recommendation_diversity(final_recommendations)
    metrics["cluster_fit"] = cluster_distribution_score(final_recommendations, target_times)

    # novidade
    metrics["novidade"] = novelty_score(final_recommendations, clustered_df)

    # tempo total
    metrics["tempo_accuracy"] = time_accuracy(final_recommendations, target_times)

    return metrics


def tudo(period):
    final_recommendations, clustered_df, time = recommend_new(period)

    final_recommendations.to_csv(f"{DRIVER_PATH}final_recommendations.json", index=False, encoding="utf-8")
    pretty_print_recommendations(final_recommendations, time)

    metrics = evaluate_recommendations(final_recommendations, clustered_df, time)
    print("\n### Métricas do modelo ###\n")
    for k, v in metrics.items():
        print(f"{k:20s} : {v:.4f}")

tudo("manha")
tudo("tarde")
tudo("noite")


'''
manha
Cluster 1: 1153730.362 ms
Cluster 2: 546503.856 ms
Cluster 0: 303613.253 ms
silhouette           : 0.2288
diversidade          : 1.2575
cluster_fit          : 0.9913
novidade             : 1.3059
tempo_accuracy       : 0.8981

tarde
Cluster 1: 1043789.51 ms
Cluster 2: 604299.19 ms
Cluster 0: 274681.45 ms
silhouette           : 0.1853
diversidade          : 1.2219
cluster_fit          : 0.9238
novidade             : 1.1935
tempo_accuracy       : 0.6260

noite
Cluster 2: 267279.842 ms
Cluster 0: 267279.842 ms
Cluster 1: 267279.842 ms
silhouette           : 0.2270
diversidade          : 1.3345
cluster_fit          : 0.7778
novidade             : 1.2578
tempo_accuracy       : 0.5618
'''