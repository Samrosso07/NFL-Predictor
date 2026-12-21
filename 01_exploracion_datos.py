"""
01_exploracion_datos.py

Descarga el histórico de partidos NFL (2005-2025) y el calendario completo de
la temporada 2026 (temporada regular + playoffs) desde nflverse, y los guarda
como CSV para las siguientes etapas del pipeline.

También descarga las estadísticas por partido de los quarterbacks, que usa
el ajuste por QB titular del modelo (03_modelo_elo.py). El historial
2005-2025 se guarda una sola vez en data/nfl_qb_partidos_historico.csv; cada
corrida solo descarga la temporada actual.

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

# Estadísticas semanales por jugador (un archivo por temporada)
URL_ESTADISTICAS = (
    "https://github.com/nflverse/nflverse-data/releases/download/"
    "stats_player/stats_player_week_{temporada}.csv"
)

TEMPORADA_ACTUAL = 2026
PRIMERA_TEMPORADA = 2005

FEATURES = [
    "game_id", "season", "game_type", "week", "gameday", "location",
    "away_team", "away_score", "home_team", "home_score", "result",
    # QB titular de cada equipo en el partido (para el ajuste por QB)
    "home_qb_id", "away_qb_id", "home_qb_name", "away_qb_name",
]

COLUMNAS_QB = [
    "season", "week", "season_type", "game_id", "player_id", "player_display_name", "team",
    "completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions",
    "sacks_suffered", "carries", "rushing_yards", "rushing_tds",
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


def descargar_estadisticas_qb(temporada, titulares):
    """Filas de quarterbacks (o de cualquier jugador que fue QB titular) de una temporada."""
    estadisticas = pd.read_csv(URL_ESTADISTICAS.format(temporada=temporada), low_memory=False)
    es_qb = (estadisticas["position"] == "QB") | estadisticas["player_id"].isin(titulares)
    return estadisticas.loc[es_qb, COLUMNAS_QB]


def guardar_estadisticas_qb(
    partidos,
    ruta_historico="data/nfl_qb_partidos_historico.csv",
    ruta_actual="data/nfl_qb_partidos_2026.csv",
):
    titulares = set(partidos["home_qb_id"].dropna()) | set(partidos["away_qb_id"].dropna())

    # Historial: se descarga solo si todavía no existe (son ~150 MB de archivos
    # completos para quedarnos con ~1 MB de filas de QB).
    if not os.path.exists(ruta_historico):
        print("📥 Descargando estadísticas históricas de QB (solo la primera vez)...")
        historico = pd.concat(
            [descargar_estadisticas_qb(t, titulares) for t in range(PRIMERA_TEMPORADA, TEMPORADA_ACTUAL)],
            ignore_index=True,
        )
        historico.to_csv(ruta_historico, index=False)
        print(f"💾 Historial de QB guardado: {len(historico)} filas")

    try:
        actual = descargar_estadisticas_qb(TEMPORADA_ACTUAL, titulares)
    except Exception as e:  # noqa: BLE001 - p. ej. pretemporada, aún no hay archivo
        print(f"⚠️ No se pudieron descargar las estadísticas de QB {TEMPORADA_ACTUAL}: {e}")
        print("   El ajuste por QB seguirá funcionando, pero sin los partidos de esta temporada.")
        actual = pd.DataFrame(columns=COLUMNAS_QB)
    actual.to_csv(ruta_actual, index=False)
    print(f"🏈 Estadísticas de QB {TEMPORADA_ACTUAL}: {len(actual)} filas")


if __name__ == "__main__":
    partidos = cargar_partidos()
    guardar_historico(partidos)
    guardar_calendario_actual(partidos)
    guardar_estadisticas_qb(partidos)
