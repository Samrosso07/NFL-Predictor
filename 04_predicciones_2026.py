"""
04_predicciones_2026.py

Calcula el rating Elo ACTUAL de cada equipo (después del último partido
jugado de 2026) y predice cada partido de la temporada 2026:

- Partidos ya jugados: se guarda la probabilidad que el modelo tenía ANTES
  del partido (rating de ese momento), para poder evaluar si acertó.
- Partidos por jugar (temporada regular y playoffs ya programados): se usa
  el rating actual + el ajuste por el QB que se espera que sea titular:
    1. el que indique data/qb_titulares_manual.csv (si lo llenas tú, p. ej.
       por una lesión que todavía no refleja nflverse),
    2. si no, el titular proyectado por nflverse para ese partido,
    3. si no, el último QB titular del equipo.

También proyecta la tabla de posiciones: victorias reales + victorias
esperadas en los partidos restantes.
"""

import os

import pandas as pd

TEMPORADA = 2026
HFA = 65
# Deben coincidir con 03_modelo_elo.py
K_QB = 3.0
PREVIO_QB = 14.0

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


class AjustesQB:
    """Ajuste Elo de cada QB (calculado en 03) y QB titular esperado por equipo."""

    def __init__(self, df_ratings_qb, df_hist, df_temporada, ruta_manual):
        self.ajuste = dict(zip(df_ratings_qb["qb_id"], df_ratings_qb["Ajuste_Elo"]))
        self.nombre = dict(zip(df_ratings_qb["qb_id"], df_ratings_qb["QB"]))
        # Referencia de la liga (ajuste 0), para QB sin historial
        fila = df_ratings_qb.iloc[0]
        referencia = fila["Rating_VALUE"] - fila["Ajuste_Elo"] / K_QB
        self.ajuste_sin_historial = round(K_QB * (PREVIO_QB - referencia), 1)

        # Último titular de cada equipo
        self.titular = {}
        for _, row in df_hist.iterrows():
            for lado in ("home", "away"):
                if pd.notna(row[f"{lado}_qb_id"]):
                    self.titular[row[f"{lado}_team"]] = row[f"{lado}_qb_id"]
                    self.nombre.setdefault(row[f"{lado}_qb_id"], row[f"{lado}_qb_name"])

        # Titular proyectado por nflverse en el próximo partido de cada equipo
        con_proximo = set()
        for _, row in df_temporada[df_temporada["home_score"].isna()].iterrows():
            for lado in ("home", "away"):
                equipo, qb_id = row[f"{lado}_team"], row[f"{lado}_qb_id"]
                if equipo in con_proximo:
                    continue
                con_proximo.add(equipo)
                if pd.notna(qb_id):
                    self.titular[equipo] = qb_id
                    self.nombre.setdefault(qb_id, row[f"{lado}_qb_name"])

        # Titulares manuales (por nombre, tal como aparece en data/nfl_qb_ratings.csv)
        self.manual = {}
        if os.path.exists(ruta_manual):
            por_nombre = {n.lower(): q for q, n in self.nombre.items() if isinstance(n, str)}
            for _, row in pd.read_csv(ruta_manual, comment="#").iterrows():
                qb_id = por_nombre.get(str(row["qb"]).strip().lower(), f"manual:{row['qb']}")
                self.nombre.setdefault(qb_id, row["qb"])
                self.manual[row["equipo"]] = qb_id
                print(f"✋ QB titular manual: {row['equipo']} -> {row['qb']}"
                      + ("" if qb_id in self.ajuste else " (sin historial: ajuste de QB nuevo)"))
            self.titular.update(self.manual)

    def de(self, qb_id):
        return self.ajuste.get(qb_id, self.ajuste_sin_historial)

    def qb_partido(self, equipo, qb_proyectado):
        if equipo in self.manual:
            return self.manual[equipo]
        if pd.notna(qb_proyectado):
            return qb_proyectado
        return self.titular.get(equipo)


def predecir_temporada(df_temporada, df_hist, elo_actual, qbs, temporada=TEMPORADA):
    # Probabilidades y ajustes pre-partido de los juegos ya jugados (calculados en 03).
    jugados = df_hist[df_hist["season"] == temporada].set_index("game_id")

    predicciones = []
    for _, row in df_temporada.iterrows():
        eq_local = row["home_team"]
        eq_visita = row["away_team"]

        if row["game_id"] in jugados.index:
            previo = jugados.loc[row["game_id"]]
            prob_local = previo["prob_local"]
            qb_local, qb_visita = previo["home_qb_id"], previo["away_qb_id"]
            ajuste_local, ajuste_visita = previo["ajuste_qb_local"], previo["ajuste_qb_visita"]
        else:
            qb_local = qbs.qb_partido(eq_local, row["home_qb_id"])
            qb_visita = qbs.qb_partido(eq_visita, row["away_qb_id"])
            ajuste_local, ajuste_visita = qbs.de(qb_local), qbs.de(qb_visita)
            prob_local = calcular_probabilidad(
                elo_actual.get(eq_local, 1500) + ajuste_local,
                elo_actual.get(eq_visita, 1500) + ajuste_visita,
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
            "qb_local": qbs.nombre.get(qb_local),
            "qb_visita": qbs.nombre.get(qb_visita),
            "ajuste_qb_local": round(ajuste_local, 1),
            "ajuste_qb_visita": round(ajuste_visita, 1),
            "prob_local": round(prob_local, 4),
            "prob_visita": round(1 - prob_local, 4),
        })

    df_predicciones = pd.DataFrame(predicciones)
    jugados = df_predicciones["game_id"].isin(jugados.index).sum()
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
    ruta_ratings_qb="data/nfl_qb_ratings.csv",
    ruta_qb_manual="data/qb_titulares_manual.csv",
):
    df_hist = pd.read_csv(ruta_historico_elo)
    df_2026 = pd.read_csv(ruta_calendario_2026)
    elo_actual, equipos = calcular_elo_actual(df_hist)
    qbs = AjustesQB(pd.read_csv(ruta_ratings_qb), df_hist, df_2026, ruta_qb_manual)

    # Elo = Elo del equipo + ajuste por su QB titular esperado
    df_elo = pd.DataFrame([
        {
            "Equipo": eq,
            "Elo": round(elo_actual[eq] + qbs.de(qbs.titular.get(eq)), 1),
            "Elo_Base": elo_actual[eq],
            "QB": qbs.nombre.get(qbs.titular.get(eq)),
            "Ajuste_QB": qbs.de(qbs.titular.get(eq)),
        }
        for eq in equipos
    ]).sort_values(by="Elo", ascending=False)
    df_elo.to_csv(ruta_elo_actual, index=False)
    print("✅ Ratings Elo actuales (con QB titular) listos.")

    df_predicciones = predecir_temporada(df_2026, df_hist, elo_actual, qbs)
    df_predicciones.to_csv(ruta_predicciones, index=False)

    df_standings = calcular_standings(df_predicciones, df_2026, equipos)
    df_standings.to_csv(ruta_standings, index=False)

    return df_predicciones, df_standings


if __name__ == "__main__":
    main()
