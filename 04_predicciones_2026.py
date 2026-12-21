"""
04_predicciones_2026.py

Calcula el rating Elo ACTUAL de cada equipo (después del último partido
jugado de 2026) y predice cada partido de la temporada 2026:

- Partidos ya jugados: se guarda la probabilidad que el modelo tenía ANTES
  del partido (rating de ese momento), para poder evaluar si acertó.
- Partidos por jugar (temporada regular y playoffs ya programados): se usa
  el rating actual.

También proyecta la tabla de posiciones: victorias reales + victorias
esperadas en los partidos restantes.
"""

import pandas as pd

TEMPORADA = 2026
HFA = 65

NFL_ESTRUCTURA = {
    # AFC EAST
    "BUF": {"conferencia": "AFC", "division": "AFC East"},
    "MIA": {"conferencia": "AFC", "division": "AFC East"},
    "NE": {"conferencia": "AFC", "division": "AFC East"},
    "NYJ": {"conferencia": "AFC", "division": "AFC East"},
    # AFC NORTH
    "BAL": {"conferencia": "AFC", "division": "AFC North"},
    "CIN": {"conferencia": "AFC", "division": "AFC North"},
    "CLE": {"conferencia": "AFC", "division": "AFC North"},
    "PIT": {"conferencia": "AFC", "division": "AFC North"},
    # AFC SOUTH
    "HOU": {"conferencia": "AFC", "division": "AFC South"},
    "IND": {"conferencia": "AFC", "division": "AFC South"},
    "JAX": {"conferencia": "AFC", "division": "AFC South"},
    "TEN": {"conferencia": "AFC", "division": "AFC South"},
    # AFC WEST
    "DEN": {"conferencia": "AFC", "division": "AFC West"},
    "KC": {"conferencia": "AFC", "division": "AFC West"},
    "LV": {"conferencia": "AFC", "division": "AFC West"},
    "LAC": {"conferencia": "AFC", "division": "AFC West"},
    # NFC EAST
    "DAL": {"conferencia": "NFC", "division": "NFC East"},
    "NYG": {"conferencia": "NFC", "division": "NFC East"},
    "PHI": {"conferencia": "NFC", "division": "NFC East"},
    "WAS": {"conferencia": "NFC", "division": "NFC East"},
    # NFC NORTH
    "CHI": {"conferencia": "NFC", "division": "NFC North"},
    "DET": {"conferencia": "NFC", "division": "NFC North"},
    "GB": {"conferencia": "NFC", "division": "NFC North"},
    "MIN": {"conferencia": "NFC", "division": "NFC North"},
    # NFC SOUTH
    "ATL": {"conferencia": "NFC", "division": "NFC South"},
    "CAR": {"conferencia": "NFC", "division": "NFC South"},
    "NO": {"conferencia": "NFC", "division": "NFC South"},
    "TB": {"conferencia": "NFC", "division": "NFC South"},
    # NFC WEST
    "ARI": {"conferencia": "NFC", "division": "NFC West"},
    "LA": {"conferencia": "NFC", "division": "NFC West"},
    "SF": {"conferencia": "NFC", "division": "NFC West"},
    "SEA": {"conferencia": "NFC", "division": "NFC West"},
}


def regresion_media(rating, elo_inicial=1500):
    return (2 / 3 * rating) + (1 / 3 * elo_inicial)


def ventaja_local(location, hfa=HFA):
    return 0 if location == "Neutral" else hfa


def calcular_probabilidad(rating_local, rating_visita, hfa=HFA):
    diferencia = (rating_local + hfa) - rating_visita
    return 1 / (1 + 10 ** (-diferencia / 400))


def calcular_elo_actual(df_hist, temporada=TEMPORADA):
    """Rating de cada equipo tras su último partido jugado.

    Si el último partido es de una temporada anterior (p. ej. antes de la
    semana 1), se aplica la regresión a la media de inicio de temporada.
    """
    equipos = set(df_hist["home_team"]).union(set(df_hist["away_team"]))
    elo_actual = {}

    for equipo in equipos:
        df_equipo = df_hist[(df_hist["home_team"] == equipo) | (df_hist["away_team"] == equipo)]
        ultimo_juego = df_equipo.iloc[-1]

        if ultimo_juego["home_team"] == equipo:
            rating = ultimo_juego["elo_local_post"]
        else:
            rating = ultimo_juego["elo_visita_post"]

        if ultimo_juego["season"] < temporada:
            rating = regresion_media(rating)
        elo_actual[equipo] = round(rating, 2)

    return elo_actual, equipos


def predecir_temporada(df_temporada, df_hist, elo_actual, temporada=TEMPORADA):
    # Probabilidades pre-partido de los juegos ya jugados (calculadas en 03).
    prob_pre_partido = (
        df_hist[df_hist["season"] == temporada].set_index("game_id")["prob_local"].to_dict()
    )

    predicciones = []
    for _, row in df_temporada.iterrows():
        eq_local = row["home_team"]
        eq_visita = row["away_team"]

        if row["game_id"] in prob_pre_partido:
            prob_local = prob_pre_partido[row["game_id"]]
        else:
            prob_local = calcular_probabilidad(
                elo_actual.get(eq_local, 1500),
                elo_actual.get(eq_visita, 1500),
                ventaja_local(row["location"]),
            )

        predicciones.append({
            "game_id": row["game_id"],
            "season": row["season"],
            "game_type": row["game_type"],
            "week": row["week"],
            "home_team": eq_local,
            "away_team": eq_visita,
            "location": row["location"],
            "prob_local": round(prob_local, 4),
            "prob_visita": round(1 - prob_local, 4),
        })

    df_predicciones = pd.DataFrame(predicciones)
    jugados = df_predicciones["game_id"].isin(prob_pre_partido).sum()
    print(f"🏈 {len(df_predicciones)} partidos de {temporada} procesados "
          f"({jugados} ya jugados, {len(df_predicciones) - jugados} por jugar).")
    return df_predicciones


def calcular_standings(df_predicciones, df_temporada, equipos):
    """Victorias reales + victorias esperadas en los partidos que faltan."""
    reg = df_predicciones[df_predicciones["game_type"] == "REG"].merge(
        df_temporada[["game_id", "result"]], on="game_id", how="left"
    )
    victorias = {equipo: 0.0 for equipo in equipos}
    empates = {equipo: 0 for equipo in equipos}
    partidos = {equipo: 0 for equipo in equipos}

    for _, row in reg.iterrows():
        local, visita = row["home_team"], row["away_team"]
        partidos[local] += 1
        partidos[visita] += 1
        if pd.isna(row["result"]):
            victorias[local] += row["prob_local"]
            victorias[visita] += row["prob_visita"]
        elif row["result"] > 0:
            victorias[local] += 1
        elif row["result"] < 0:
            victorias[visita] += 1
        else:
            empates[local] += 1
            empates[visita] += 1

    df_standings = pd.DataFrame([
        {
            "Equipo": eq,
            "Victorias_Proyectadas": round(victorias[eq], 1),
            "Derrotas_Proyectadas": round(partidos[eq] - victorias[eq] - empates[eq], 1),
        }
        for eq in equipos
    ]).sort_values(by="Victorias_Proyectadas", ascending=False)

    df_standings["Conferencia"] = df_standings["Equipo"].map(lambda x: NFL_ESTRUCTURA[x]["conferencia"])
    df_standings["Division"] = df_standings["Equipo"].map(lambda x: NFL_ESTRUCTURA[x]["division"])
    df_standings = df_standings[["Equipo", "Conferencia", "Division", "Victorias_Proyectadas", "Derrotas_Proyectadas"]]

    return df_standings


def main(
    ruta_historico_elo="data/nfl_historico_con_elo.csv",
    ruta_calendario_2026="data/nfl_calendario_2026_clean.csv",
    ruta_predicciones="data/nfl_predicciones_2026.csv",
    ruta_standings="data/nfl_standings_2026.csv",
    ruta_elo_actual="data/nfl_elo_actual_2026.csv",
):
    df_hist = pd.read_csv(ruta_historico_elo)
    elo_actual, equipos = calcular_elo_actual(df_hist)
    pd.DataFrame(
        sorted(elo_actual.items(), key=lambda x: -x[1]), columns=["Equipo", "Elo"]
    ).to_csv(ruta_elo_actual, index=False)
    print("✅ Ratings Elo actuales listos.")

    df_2026 = pd.read_csv(ruta_calendario_2026)
    df_predicciones = predecir_temporada(df_2026, df_hist, elo_actual)
    df_predicciones.to_csv(ruta_predicciones, index=False)

    df_standings = calcular_standings(df_predicciones, df_2026, equipos)
    df_standings.to_csv(ruta_standings, index=False)

    return df_predicciones, df_standings


if __name__ == "__main__":
    main()
