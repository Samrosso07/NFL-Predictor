"""
01_exploracion_datos.py

Descarga el histórico de partidos NFL (2005-2025) y el calendario completo de
la temporada 2026 (temporada regular + playoffs) desde nflverse, y los guarda
como CSV para las siguientes etapas del pipeline.

Antes se usaba nfl_data_py.import_schedules(), pero esa librería lee el
archivo desde habitatring.com, que dejó de existir (HTTP 404 desde
diciembre 2026). nflverse publica exactamente el mismo archivo en GitHub, así
que lo leemos directamente de ahí.
"""

import os

import pandas as pd

# Mismo archivo (games.csv de Lee Sharpe / nflverse) en dos ubicaciones
# oficiales. Si la primera falla se intenta la segunda.
FUENTES_PARTIDOS = [
    "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv",
    "https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv",
]

TEMPORADA_ACTUAL = 2026
PRIMERA_TEMPORADA = 2005

FEATURES = [
    "game_id", "season", "game_type", "week", "gameday", "location",
    "away_team", "away_score", "home_team", "home_score", "result",
]

os.makedirs("data", exist_ok=True)


def cargar_partidos(fuentes=FUENTES_PARTIDOS):
    errores = []
    for url in fuentes:
        try:
            partidos = pd.read_csv(url, low_memory=False)
            print(f"📥 Partidos descargados desde {url}: {len(partidos)}")
            return partidos
        except Exception as e:  # noqa: BLE001 - se reintenta con la siguiente fuente
            errores.append(f"{url}: {e}")
            print(f"⚠️ No se pudo descargar {url}: {e}")
    raise RuntimeError("No se pudo descargar el calendario de ninguna fuente:\n" + "\n".join(errores))


def guardar_historico(partidos, ruta_salida="data/nfl_partidos_historico.csv"):
    historico = partidos[
        (partidos["season"] >= PRIMERA_TEMPORADA) & (partidos["season"] < TEMPORADA_ACTUAL)
    ]
    print(f"Partidos históricos {PRIMERA_TEMPORADA}-{TEMPORADA_ACTUAL - 1}: {len(historico)}")
    historico[FEATURES].to_csv(ruta_salida, index=False)
    return historico[FEATURES]


def guardar_calendario_actual(partidos, ruta_salida="data/nfl_calendario_2026.csv"):
    # Se guarda la temporada completa: temporada regular (REG) y, en cuanto
    # nflverse las publica, las rondas de playoffs (WC, DIV, CON, SB).
    temporada = partidos[partidos["season"] == TEMPORADA_ACTUAL].copy()

    reg = temporada[temporada["game_type"] == "REG"]
    post = temporada[temporada["game_type"] != "REG"]

    print(f"🏈 Partidos de temporada regular {TEMPORADA_ACTUAL}: {len(reg)} (Esperados: 272)")
    print(f"⏳ Partidos de temporada regular pendientes (sin marcador): {reg['home_score'].isna().sum()}")
    print(f"🏆 Partidos de playoffs publicados: {len(post)} "
          f"(jugados: {post['home_score'].notna().sum()})")

    temporada.to_csv(ruta_salida, index=False)
    return temporada


if __name__ == "__main__":
    partidos = cargar_partidos()
    guardar_historico(partidos)
    guardar_calendario_actual(partidos)
