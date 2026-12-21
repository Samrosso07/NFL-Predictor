"""
03_modelo_elo.py

Calcula ratings Elo partido a partido para todo el histórico (2005-2025) y
continúa con los partidos ya jugados de la temporada 2026 (temporada regular
y playoffs), aplicando ventaja de local (HFA) y regresión a la media entre
temporadas. Así el rating de cada equipo refleja su nivel actual, que es el
que se necesita para predecir los partidos restantes y los playoffs.

En sedes neutrales (Super Bowl y partidos internacionales) no se aplica
ventaja de local.

Ajuste por QB titular: cada quarterback tiene su propio rating, el promedio
móvil de su VALUE por partido (una fórmula de estadísticas de pase y carrera
basada en la que publicó FiveThirtyEight). Antes de cada partido, el rating
del equipo se ajusta según qué tan bueno es el QB que va a ser titular:

    ajuste = K_QB * (rating del QB titular - rating del QB titular promedio de la liga)

La probabilidad usa (Elo del equipo + ajuste), y el Elo del equipo se
actualiza con esa probabilidad: si un equipo pierde con su QB suplente, su
Elo baja menos porque esa derrota ya era más esperable.

Valida la precisión del modelo (incluyendo playoffs) y guarda el historial
con los ratings.
"""

import pandas as pd

K_FACTOR = 20
HFA = 65
ELO_INICIAL = 1500

# Ajuste por QB titular. K_QB y ALFA_QB se eligieron minimizando el Brier en
# 2006-2019 y se comprobaron en 2020-2025 (temporadas no usadas para elegirlos).
K_QB = 3.0          # puntos Elo por cada punto de VALUE
ALFA_QB = 0.1       # peso del último partido en el rating del QB (≈ últimos 10 partidos)
PREVIO_QB = 14.0    # VALUE inicial de un QB sin historial (promedio de los debutantes 2005-2019)
# La referencia (ajuste 0) es el rating promedio de los QB titulares vigentes de
# los 32 equipos. Solo centra la escala: se cancela entre local y visita, así
# que no cambia ninguna probabilidad, pero evita que el rating "suba" con los
# años porque la liga pasa cada vez más.

RONDAS_PLAYOFFS = ["WC", "DIV", "CON", "SB"]


def ventaja_local(location, hfa=HFA):
    return 0 if location == "Neutral" else hfa


def calcular_probabilidad(rating_local, rating_visita, hfa=HFA):
    diferencia = (rating_local + hfa) - rating_visita
    return 1 / (1 + 10 ** (-diferencia / 400))


def regresion_media(rating, elo_inicial=ELO_INICIAL):
    return (2 / 3 * rating) + (1 / 3 * elo_inicial)


def calcular_value(df_qb):
    """VALUE de un QB en un partido (fórmula basada en la de FiveThirtyEight)."""
    return (
        -2.2 * df_qb["attempts"]
        + 3.7 * df_qb["completions"]
        + df_qb["passing_yards"] / 5
        + 11.3 * df_qb["passing_tds"]
        - 14.1 * df_qb["passing_interceptions"]
        - 8 * df_qb["sacks_suffered"]
        - 1.1 * df_qb["carries"]
        + 0.6 * df_qb["rushing_yards"]
        + 15.9 * df_qb["rushing_tds"]
    )


def ajuste_qb(rating_qb, referencia):
    return K_QB * (rating_qb - referencia)


def referencia_liga(titular_vigente, ratings_qb):
    """Rating promedio de los QB titulares vigentes de cada equipo."""
    ratings = [ratings_qb[qb]["rating"] for qb in titular_vigente.values()]
    return sum(ratings) / len(ratings) if ratings else PREVIO_QB


def calcular_historial_elo(df, value_por_partido):
    """value_por_partido: {(game_id, player_id): VALUE} de los QB."""
    equipos = pd.concat([df["home_team"], df["away_team"]]).unique()
    ratings = {equipo: ELO_INICIAL for equipo in equipos}
    ratings_qb = {}  # player_id -> {"rating", "partidos", "nombre", "equipo", "season", "week"}
    titular_vigente = {}  # equipo -> player_id de su último QB titular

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

        # Ajuste por el QB titular de cada equipo (con lo que se sabía antes del partido)
        referencia = referencia_liga(titular_vigente, ratings_qb)
        ajustes = []
        for qb_id in (row.get("home_qb_id"), row.get("away_qb_id")):
            if pd.isna(qb_id):
                ajustes.append(0.0)
            else:
                ajustes.append(ajuste_qb(ratings_qb.get(qb_id, {}).get("rating", PREVIO_QB), referencia))
        ajuste_local, ajuste_visita = ajustes

        prob_local = calcular_probabilidad(
            elo_local_pre + ajuste_local, elo_visita_pre + ajuste_visita, ventaja_local(row.get("location"))
        )
        prob_visita = 1 - prob_local

        if row["result"] > 0:
            res_local, res_visita = 1, 0
        elif row["result"] < 0:
            res_local, res_visita = 0, 1
        else:
            res_local, res_visita = 0.5, 0.5

        ratings[equipo_local] = elo_local_pre + K_FACTOR * (res_local - prob_local)
        ratings[equipo_visita] = elo_visita_pre + K_FACTOR * (res_visita - prob_visita)

        # Después del partido: actualizar el rating de cada QB titular con su VALUE
        for qb_id, nombre, equipo in (
            (row.get("home_qb_id"), row.get("home_qb_name"), equipo_local),
            (row.get("away_qb_id"), row.get("away_qb_name"), equipo_visita),
        ):
            if pd.isna(qb_id):
                continue
            qb = ratings_qb.setdefault(qb_id, {"rating": PREVIO_QB, "partidos": 0})
            value = value_por_partido.get((row["game_id"], qb_id))
            if value is not None:
                qb["rating"] = (1 - ALFA_QB) * qb["rating"] + ALFA_QB * value
                qb["partidos"] += 1
            qb.update(nombre=nombre, equipo=equipo, season=row["season"], week=row["week"])
            titular_vigente[equipo] = qb_id

        registro = row.to_dict()
        registro["elo_local_pre"] = round(elo_local_pre, 2)
        registro["elo_visita_pre"] = round(elo_visita_pre, 2)
        registro["ajuste_qb_local"] = round(ajuste_local, 1)
        registro["ajuste_qb_visita"] = round(ajuste_visita, 1)
        registro["prob_local"] = round(prob_local, 4)
        registro["elo_local_post"] = round(ratings[equipo_local], 2)
        registro["elo_visita_post"] = round(ratings[equipo_visita], 2)

        historial_elo.append(registro)

    referencia = referencia_liga(titular_vigente, ratings_qb)
    df_ratings_qb = pd.DataFrame([
        {
            "qb_id": qb_id,
            "QB": datos["nombre"],
            "Equipo": datos["equipo"],
            "Rating_VALUE": round(datos["rating"], 2),
            "Ajuste_Elo": round(ajuste_qb(datos["rating"], referencia), 1),
            "Partidos": datos["partidos"],
            "Ultima_Temporada": int(datos["season"]),
            "Ultima_Semana": int(datos["week"]),
        }
        for qb_id, datos in ratings_qb.items()
    ]).sort_values(by=["Ultima_Temporada", "Ajuste_Elo"], ascending=False)

    return pd.DataFrame(historial_elo), df_ratings_qb


def cargar_value_qb(rutas):
    df_qb = pd.concat([pd.read_csv(r) for r in rutas], ignore_index=True)
    df_qb["VALUE"] = calcular_value(df_qb)
    print(f"🧮 VALUE calculado para {len(df_qb)} partidos de QB")
    return {(g, p): v for g, p, v in zip(df_qb["game_id"], df_qb["player_id"], df_qb["VALUE"])}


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
    rutas_qb=("data/nfl_qb_partidos_historico.csv", "data/nfl_qb_partidos_2026.csv"),
    ruta_ratings_qb="data/nfl_qb_ratings.csv",
):
    df = pd.read_csv(ruta_entrada)

    # Partidos de 2026 que ya tienen marcador (temporada regular y playoffs).
    df_actual = pd.read_csv(ruta_temporada_actual)
    df_actual = df_actual.dropna(subset=["home_score", "away_score"])
    print(f"➕ Partidos de la temporada actual ya jugados que alimentan el Elo: {len(df_actual)}")

    df = pd.concat([df, df_actual], ignore_index=True).sort_values(by=["season", "week"], kind="stable")

    df_historial, df_ratings_qb = calcular_historial_elo(df, cargar_value_qb(rutas_qb))
    validar_modelo(df_historial)

    df_historial.to_csv(ruta_salida, index=False)
    df_ratings_qb.to_csv(ruta_ratings_qb, index=False)
    print(f"💾 Historial con cálculo Elo guardado en '{ruta_salida}'")
    print(f"💾 Ratings de {len(df_ratings_qb)} QB guardados en '{ruta_ratings_qb}'")
    return df_historial


if __name__ == "__main__":
    main()
