"""
03_modelo_elo.py

Calcula ratings Elo partido a partido para todo el histórico (2005-2025) y
continúa con los partidos ya jugados de la temporada 2026 (temporada regular
y playoffs), aplicando ventaja de local (HFA) y regresión a la media entre
temporadas. Así el rating de cada equipo refleja su nivel actual, que es el
que se necesita para predecir los partidos restantes y los playoffs.

En sedes neutrales (Super Bowl y partidos internacionales) no se aplica
ventaja de local.

Valida la precisión del modelo (incluyendo playoffs) y guarda el historial
con los ratings.
"""

import pandas as pd

K_FACTOR = 20
HFA = 65
ELO_INICIAL = 1500

RONDAS_PLAYOFFS = ["WC", "DIV", "CON", "SB"]


def ventaja_local(location, hfa=HFA):
    return 0 if location == "Neutral" else hfa


def calcular_probabilidad(rating_local, rating_visita, hfa=HFA):
    diferencia = (rating_local + hfa) - rating_visita
    return 1 / (1 + 10 ** (-diferencia / 400))


def regresion_media(rating, elo_inicial=ELO_INICIAL):
    return (2 / 3 * rating) + (1 / 3 * elo_inicial)


def calcular_historial_elo(df):
    equipos = pd.concat([df["home_team"], df["away_team"]]).unique()
    ratings = {equipo: ELO_INICIAL for equipo in equipos}

    historial_elo = []
    temporada_actual = df["season"].min()

    for _, row in df.iterrows():
        if row["season"] > temporada_actual:
            for equipo in ratings:
                ratings[equipo] = regresion_media(ratings[equipo])
            temporada_actual = row["season"]

        equipo_local = row["home_team"]
        equipo_visita = row["away_team"]

        elo_local_pre = ratings[equipo_local]
        elo_visita_pre = ratings[equipo_visita]

        prob_local = calcular_probabilidad(elo_local_pre, elo_visita_pre, ventaja_local(row.get("location")))
        prob_visita = 1 - prob_local

        if row["result"] > 0:
            res_local, res_visita = 1, 0
        elif row["result"] < 0:
            res_local, res_visita = 0, 1
        else:
            res_local, res_visita = 0.5, 0.5

        ratings[equipo_local] = elo_local_pre + K_FACTOR * (res_local - prob_local)
        ratings[equipo_visita] = elo_visita_pre + K_FACTOR * (res_visita - prob_visita)

        registro = row.to_dict()
        registro["elo_local_pre"] = round(elo_local_pre, 2)
        registro["elo_visita_pre"] = round(elo_visita_pre, 2)
        registro["prob_local"] = round(prob_local, 4)
        registro["elo_local_post"] = round(ratings[equipo_local], 2)
        registro["elo_visita_post"] = round(ratings[equipo_visita], 2)

        historial_elo.append(registro)

    return pd.DataFrame(historial_elo)


def evaluar_predicciones(df):
    """Precisión (% de favoritos que ganaron) y Brier score, sin empates."""
    df = df[df["result"] != 0]
    if df.empty:
        return None
    gano_local = (df["result"] > 0).astype(float)
    acierto = ((df["prob_local"] > 0.5) == (df["result"] > 0)).mean()
    brier = ((df["prob_local"] - gano_local) ** 2).mean()
    return {"partidos": len(df), "precision": acierto * 100, "brier": brier}


def validar_modelo(df_historial, temporada_actual=2026):
    pasado = df_historial[df_historial["season"] < temporada_actual]

    def imprimir(etiqueta, metricas):
        if metricas:
            print(f"🎯 {etiqueta}: {metricas['precision']:.2f}% "
                  f"({metricas['partidos']} partidos, Brier {metricas['brier']:.3f})")

    imprimir(f"Precisión Global Histórica (2005-{temporada_actual - 1})", evaluar_predicciones(pasado))
    imprimir(f"Precisión Temporada {temporada_actual - 1}",
             evaluar_predicciones(pasado[pasado["season"] == temporada_actual - 1]))
    imprimir(f"Precisión Temporada {temporada_actual} (hasta hoy)",
             evaluar_predicciones(df_historial[df_historial["season"] == temporada_actual]))

    playoffs = pasado[pasado["game_type"].isin(RONDAS_PLAYOFFS)]
    imprimir(f"Precisión en Playoffs (2005-{temporada_actual - 1})", evaluar_predicciones(playoffs))
    for ronda in RONDAS_PLAYOFFS:
        imprimir(f"   Ronda {ronda}", evaluar_predicciones(playoffs[playoffs["game_type"] == ronda]))


def main(
    ruta_entrada="data/nfl_historico_clean.csv",
    ruta_temporada_actual="data/nfl_calendario_2026_clean.csv",
    ruta_salida="data/nfl_historico_con_elo.csv",
):
    df = pd.read_csv(ruta_entrada)

    # Partidos de 2026 que ya tienen marcador (temporada regular y playoffs).
    df_actual = pd.read_csv(ruta_temporada_actual)
    df_actual = df_actual.dropna(subset=["home_score", "away_score"])
    print(f"➕ Partidos de la temporada actual ya jugados que alimentan el Elo: {len(df_actual)}")

    df = pd.concat([df, df_actual], ignore_index=True).sort_values(by=["season", "week"], kind="stable")

    df_historial = calcular_historial_elo(df)
    validar_modelo(df_historial)

    df_historial.to_csv(ruta_salida, index=False)
    print(f"💾 Historial con cálculo Elo guardado en '{ruta_salida}'")
    return df_historial


if __name__ == "__main__":
    main()
