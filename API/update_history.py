import json
from spotify_api import get_recently_played

DRIVER_PATH = "assets"
HISTORY_PATH = f"{DRIVER_PATH}\\history.json"

def update_history():
    new_tracks = get_recently_played(limit=40,
    select=[
        "id",
        "name",
        "artists",
        "played_at",
        "period",
        "duration_ms",
        "genres",
        "audio_features"
    ])

    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            history = json.load(f)
    except:
        history = []

    # Criar chave única para cada play
    existentes = {
        (t["id"], t["played_at"])
        for t in history
    }

    # garante que uma musica ja tocada nao seja adicionada novamente
    # se for tocada varias vezes, o played at sera diferente
    # entao ele sera adicionado varias vezes
    for t in new_tracks:
        chave = (t["id"], t["played_at"])
        if chave not in existentes:
            history.append(t)
            existentes.add(chave)

    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=4, ensure_ascii=False)

    print("Histórico atualizado.")

update_history()



'''
teste = get_recently_played(limit=3, select=[
        "id",
        "name",
        "artists",
        "played_at",
        "period",
        "duration_ms",
        "genres",
        "audio_features"
    ])
with open(f"{DRIVER_PATH}/teste.json", "w", encoding="utf-8") as f:
    json.dump(teste, f, indent=4, ensure_ascii=False)
'''