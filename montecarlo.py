"""
montecarlo.py

Simula 10,000 veces lo que falta de la temporada 2026 y los playoffs
completos (Wild Card -> Divisional -> Campeonato de Conferencia -> Super Bowl).

- Partidos ya jugados: se usa el resultado REAL (no se simulan).
- Partidos por jugar: se deciden al azar según la probabilidad Elo (Elo del
  equipo + ajuste por su QB titular esperado, ver 04_predicciones_2026.py),
  y el Elo del equipo se actualiza dentro de cada simulación (como hacía
  FiveThirtyEight). El ajuste por QB se mantiene fijo dentro de la simulación.
- Siembra 1-7 por conferencia con las reglas de desempate de la NFL
  (ver desempates.py).
- Playoffs: el sembrado 1 descansa; Wild Card 2v7, 3v6, 4v5; en la ronda
  Divisional el sembrado más alto que queda recibe al más bajo; el Super
  Bowl se juega en sede neutral (sin ventaja de local).
- Cuando nflverse publica los partidos reales de playoffs, se usan esos
  emparejamientos y, si ya se jugaron, sus resultados.

Genera:
- standings.json  (agrega po_pct: % de playoffs)
- playoffs.json   (probabilidades por ronda, bracket proyectado, partidos
                   de playoffs con su predicción y validación histórica)
- meta.json       (fecha de última actualización)
"""

import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from desempates import TablaTemporada

# 1. Parámetros
ITERACIONES = 10000
K_FACTOR = 20
HFA = 65
TEMPORADA = 2026
SEMILLA_ALEATORIA = 2026  # resultados reproducibles con los mismos datos

RONDAS = ["WC", "DIV", "CON", "SB"]
NOMBRE_RONDA = {
    "WC": "Wild Card",
    "DIV": "Divisional",
    "CON": "Campeonato de Conferencia",
    "SB": "Super Bowl",
}
# Partidos por conferencia en cada ronda (el SB es uno solo en total)
PARTIDOS_POR_RONDA = {"WC": 3, "DIV": 2, "CON": 1, "SB": 1}

nfl_estructura = {
    'BUF': {'conf': 'AFC', 'div': 'East'}, 'MIA': {'conf': 'AFC', 'div': 'East'},
    'NE':  {'conf': 'AFC', 'div': 'East'}, 'NYJ': {'conf': 'AFC', 'div': 'East'},
    'BAL': {'conf': 'AFC', 'div': 'North'},'CIN': {'conf': 'AFC', 'div': 'North'},
    'CLE': {'conf': 'AFC', 'div': 'North'},'PIT': {'conf': 'AFC', 'div': 'North'},
    'HOU': {'conf': 'AFC', 'div': 'South'},'IND': {'conf': 'AFC', 'div': 'South'},
    'JAX': {'conf': 'AFC', 'div': 'South'},'TEN': {'conf': 'AFC', 'div': 'South'},
    'DEN': {'conf': 'AFC', 'div': 'West'}, 'KC':  {'conf': 'AFC', 'div': 'West'},
    'LV':  {'conf': 'AFC', 'div': 'West'}, 'LAC': {'conf': 'AFC', 'div': 'West'},
    'DAL': {'conf': 'NFC', 'div': 'East'}, 'NYG': {'conf': 'NFC', 'div': 'East'},
    'PHI': {'conf': 'NFC', 'div': 'East'}, 'WAS': {'conf': 'NFC', 'div': 'East'},
    'CHI': {'conf': 'NFC', 'div': 'North'},'DET': {'conf': 'NFC', 'div': 'North'},
    'GB':  {'conf': 'NFC', 'div': 'North'},'MIN': {'conf': 'NFC', 'div': 'North'},
    'ATL': {'conf': 'NFC', 'div': 'South'},'CAR': {'conf': 'NFC', 'div': 'South'},
    'NO':  {'conf': 'NFC', 'div': 'South'},'TB':  {'conf': 'NFC', 'div': 'South'},
    'ARI': {'conf': 'NFC', 'div': 'West'}, 'LA':  {'conf': 'NFC', 'div': 'West'},
    'SF':  {'conf': 'NFC', 'div': 'West'}, 'SEA': {'conf': 'NFC', 'div': 'West'}
}
equipos = list(nfl_estructura.keys())
indice = {eq: i for i, eq in enumerate(equipos)}


# 2. Funciones base
def ventaja_local(neutral):
    return 0 if neutral else HFA


def calcular_prob(rating_local, rating_visita, neutral=False):
    diferencia = (rating_local + ventaja_local(neutral)) - rating_visita
    return 1 / (1 + 10 ** (-diferencia / 400))


def resultado_local(result):
    """Resultado del local a partir de result = home_score - away_score."""
    if result > 0:
        return 1.0
    if result < 0:
        return 0.0
    return 0.5


def cargar_datos():
    df_cal = pd.read_csv("data/nfl_calendario_2026_clean.csv")
    df_elo = pd.read_csv("data/nfl_elo_actual_2026.csv").set_index("Equipo")
    df_pred = pd.read_csv("data/nfl_predicciones_2026.csv")
    df_hist = pd.read_csv("data/nfl_historico_con_elo.csv")
    return df_cal, df_elo, df_pred, df_hist


# 3. Temporada regular: resultados reales + simulación vectorizada
def simular_temporada_regular(df_reg, elo_base, ajustes_partido, rng):
    """Devuelve (resultados S x G, Elo base S x T al final de la temporada).

    resultados[s, g] es el resultado del local del juego g en la simulación s.
    ajustes_partido: {game_id: (ajuste QB local, ajuste QB visita)}
    """
    n_juegos = len(df_reg)
    resultados = np.zeros((ITERACIONES, n_juegos))
    ratings = np.tile([elo_base[eq] for eq in equipos], (ITERACIONES, 1)).astype(float)

    for g, row in enumerate(df_reg.itertuples(index=False)):
        if pd.notna(row.result):
            resultados[:, g] = resultado_local(row.result)
            continue  # ya jugado: el rating actual ya incluye este partido

        h, a = indice[row.home_team], indice[row.away_team]
        ajuste_h, ajuste_a = ajustes_partido[row.game_id]
        prob_local = calcular_prob(ratings[:, h] + ajuste_h, ratings[:, a] + ajuste_a, row.location == "Neutral")
        gana_local = (rng.random(ITERACIONES) < prob_local).astype(float)
        resultados[:, g] = gana_local
        ratings[:, h] += K_FACTOR * (gana_local - prob_local)
        ratings[:, a] -= K_FACTOR * (gana_local - prob_local)

    return resultados, ratings


# 4. Playoffs
def partidos_reales_playoffs(df_cal, ajustes_partido):
    """{ronda: {frozenset({local, visita}): datos}} con los partidos publicados."""
    reales = {ronda: {} for ronda in RONDAS}
    for row in df_cal[df_cal["game_type"].isin(RONDAS)].itertuples(index=False):
        reales[row.game_type][frozenset((row.home_team, row.away_team))] = {
            "home": row.home_team,
            "away": row.away_team,
            "neutral": row.location == "Neutral" or row.game_type == "SB",
            "result": row.result,
            # QB titular esperado en ese partido concreto
            "ajustes": ajustes_partido.get(row.game_id),
        }
    return reales


def reconciliar_semillas(semillas, conf, reales):
    """Si ya están publicados los 3 Wild Card reales de la conferencia,
    ajusta la siembra para que coincida con ellos (por si algún desempate
    poco común no está modelado)."""
    wc = [p for p in reales["WC"].values() if nfl_estructura[p["home"]]["conf"] == conf]
    if len(wc) != PARTIDOS_POR_RONDA["WC"]:
        return semillas

    en_wc = {p["home"] for p in wc} | {p["away"] for p in wc}
    orden = {eq: i for i, eq in enumerate(semillas)}
    locales = sorted((p["home"] for p in wc), key=lambda eq: orden.get(eq, 99))
    rival = {p["home"]: p["away"] for p in wc}
    candidatos_1 = [eq for eq in semillas if eq not in en_wc]
    if not candidatos_1:
        return semillas
    return [candidatos_1[0]] + locales + [rival[eq] for eq in reversed(locales)]


def jugar(local, visita, neutral, ronda, ratings, ajuste_qb, reales, rnd):
    """Juega (o lee el resultado real de) un partido de playoffs. Devuelve el ganador.

    ratings: Elo base de cada equipo en esta simulación; ajuste_qb: ajuste por
    el QB titular actual de cada equipo.
    """
    ajuste_local, ajuste_visita = ajuste_qb[local], ajuste_qb[visita]
    real = reales[ronda].get(frozenset((local, visita)))
    if real is not None:
        local, visita, neutral = real["home"], real["away"], real["neutral"]
        ajuste_local, ajuste_visita = real["ajustes"] or (ajuste_qb[local], ajuste_qb[visita])

    if real is not None and pd.notna(real["result"]):
        # Ya jugado: el rating actual (03_modelo_elo.py) ya incluye este partido
        return local if resultado_local(real["result"]) >= 0.5 else visita

    prob_local = calcular_prob(ratings[local] + ajuste_local, ratings[visita] + ajuste_visita, neutral)
    res = 1.0 if rnd.random() < prob_local else 0.0
    ratings[local] += K_FACTOR * (res - prob_local)
    ratings[visita] -= K_FACTOR * (res - prob_local)
    return local if res >= 0.5 else visita


def emparejamientos(ronda, conf, pares_bracket, vivos, reales):
    """Usa los emparejamientos reales si la ronda ya está publicada completa."""
    publicados = [
        (p["home"], p["away"]) for p in reales[ronda].values()
        if conf is None or nfl_estructura[p["home"]]["conf"] == conf
    ]
    if len(publicados) == PARTIDOS_POR_RONDA[ronda] and all(
        eq in vivos for par in publicados for eq in par
    ):
        return publicados
    return pares_bracket


def simular_playoffs(semillas_por_conf, ratings, ajuste_qb, reales, rnd):
    """Devuelve {equipo: ronda más lejana alcanzada} y el campeón."""
    alcanzo = {}
    campeones_conf = {}

    for conf, semillas in semillas_por_conf.items():
        semilla = {eq: i + 1 for i, eq in enumerate(semillas)}
        por_semilla = lambda eqs: sorted(eqs, key=lambda eq: semilla.get(eq, 99))  # noqa: E731

        for eq in semillas:
            alcanzo[eq] = "WC"
        alcanzo[semillas[0]] = "DIV"  # descanso

        # Wild Card: 2v7, 3v6, 4v5
        pares = [(semillas[1], semillas[6]), (semillas[2], semillas[5]), (semillas[3], semillas[4])]
        pares = emparejamientos("WC", conf, pares, set(semillas), reales)
        ganadores = [jugar(l, v, False, "WC", ratings, ajuste_qb, reales, rnd) for l, v in pares]
        for eq in ganadores:
            alcanzo[eq] = "DIV"

        # Divisional: el mejor sembrado recibe al peor sembrado que queda
        vivos = por_semilla([semillas[0]] + ganadores)
        pares = [(vivos[0], vivos[3]), (vivos[1], vivos[2])]
        pares = emparejamientos("DIV", conf, pares, set(vivos), reales)
        ganadores = [jugar(l, v, False, "DIV", ratings, ajuste_qb, reales, rnd) for l, v in pares]
        for eq in ganadores:
            alcanzo[eq] = "CON"

        # Campeonato de Conferencia
        vivos = por_semilla(ganadores)
        pares = emparejamientos("CON", conf, [(vivos[0], vivos[1])], set(vivos), reales)
        campeon = jugar(pares[0][0], pares[0][1], False, "CON", ratings, ajuste_qb, reales, rnd)
        alcanzo[campeon] = "SB"
        campeones_conf[conf] = campeon

    # Super Bowl (sede neutral)
    afc, nfc = campeones_conf["AFC"], campeones_conf["NFC"]
    pares = emparejamientos("SB", None, [(afc, nfc)], {afc, nfc}, reales)
    campeon = jugar(pares[0][0], pares[0][1], True, "SB", ratings, ajuste_qb, reales, rnd)
    return alcanzo, campeon, (afc, nfc)


# 5. Validación histórica del modelo en playoffs
def validar_playoffs(df_hist):
    pasado = df_hist[(df_hist["season"] < TEMPORADA) & (df_hist["result"] != 0)]
    validacion = {}
    grupos = [("Todos los playoffs", pasado[pasado["game_type"].isin(RONDAS)])]
    grupos += [(NOMBRE_RONDA[r], pasado[pasado["game_type"] == r]) for r in RONDAS]
    grupos += [("Temporada regular", pasado[pasado["game_type"] == "REG"])]
    for nombre, df in grupos:
        gano_local = (df["result"] > 0).astype(float)
        validacion[nombre] = {
            "partidos": int(len(df)),
            "precision": round(float(((df["prob_local"] > 0.5) == (df["result"] > 0)).mean()) * 100, 1),
            "brier": round(float(((df["prob_local"] - gano_local) ** 2).mean()), 3),
        }
    return validacion, f"{int(pasado['season'].min())}-{int(pasado['season'].max())}"


def bracket_proyectado(conteo_semillas):
    """Para cada semilla (1..7) el equipo más probable, sin repetir equipos."""
    bracket = {}
    for conf in ["AFC", "NFC"]:
        usados = set()
        lista = []
        for s in range(7):
            candidatos = [
                (conteo_semillas[eq][s], eq) for eq in equipos
                if nfl_estructura[eq]["conf"] == conf and eq not in usados
            ]
            n, eq = max(candidatos)
            usados.add(eq)
            lista.append({"seed": s + 1, "abbr": eq, "prob": round(n / ITERACIONES * 100, 1)})
        bracket[conf] = lista
    return bracket


def partidos_playoffs_json(df_cal, df_pred):
    """Partidos de playoffs publicados con la predicción del modelo."""
    post = df_cal[df_cal["game_type"].isin(RONDAS)].merge(
        df_pred[["game_id", "prob_local", "qb_local", "qb_visita"]], on="game_id", how="left"
    )
    partidos = []
    for row in post.itertuples(index=False):
        jugado = pd.notna(row.home_score) and pd.notna(row.away_score)
        acierto = None
        if jugado and row.home_score != row.away_score:
            acierto = bool((row.prob_local > 0.5) == (row.home_score > row.away_score))
        partidos.append({
            "ronda": row.game_type,
            "nombreRonda": NOMBRE_RONDA[row.game_type],
            "week": int(row.week),
            "fecha": row.gameday,
            "home": row.home_team,
            "away": row.away_team,
            "homeQB": row.qb_local if pd.notna(row.qb_local) else None,
            "awayQB": row.qb_visita if pd.notna(row.qb_visita) else None,
            "neutral": bool(row.location == "Neutral" or row.game_type == "SB"),
            "homePct": round(row.prob_local * 100),
            "awayPct": round((1 - row.prob_local) * 100),
            "jugado": bool(jugado),
            "homeScore": int(row.home_score) if jugado else None,
            "awayScore": int(row.away_score) if jugado else None,
            "acierto": acierto,
        })
    return partidos


def main():
    print("Cargando datos base...")
    df_cal, df_elo, df_pred, df_hist = cargar_datos()
    elo_base = df_elo["Elo_Base"].to_dict()
    ajuste_qb = df_elo["Ajuste_QB"].to_dict()
    ajustes_partido = {
        g: (h, a) for g, h, a in zip(df_pred["game_id"], df_pred["ajuste_qb_local"], df_pred["ajuste_qb_visita"])
    }
    df_reg = df_cal[df_cal["game_type"] == "REG"].reset_index(drop=True)
    juegos_reg = list(zip(df_reg["home_team"], df_reg["away_team"]))
    reales = partidos_reales_playoffs(df_cal, ajustes_partido)

    rng = np.random.default_rng(SEMILLA_ALEATORIA)
    rnd = random.Random(SEMILLA_ALEATORIA)

    pendientes = int(df_reg["result"].isna().sum())
    print(f"Iniciando {ITERACIONES} simulaciones ({pendientes} partidos de temporada regular por jugar)...")
    resultados, ratings_finales = simular_temporada_regular(df_reg, elo_base, ajustes_partido, rng)

    # Victorias por simulación (empate = media victoria) para la tabla
    local = np.zeros((len(df_reg), len(equipos)))
    visita = np.zeros((len(df_reg), len(equipos)))
    local[np.arange(len(df_reg)), [indice[e] for e in df_reg["home_team"]]] = 1
    visita[np.arange(len(df_reg)), [indice[e] for e in df_reg["away_team"]]] = 1
    victorias = resultados @ local + (1 - resultados) @ visita
    partidos_por_equipo = local.sum(axis=0) + visita.sum(axis=0)

    # Contadores
    playoffs = Counter()
    division = Counter()
    conteo_semillas = {eq: [0] * 7 for eq in equipos}
    alcanzo_ronda = {r: Counter() for r in ["DIV", "CON", "SB"]}
    campeon_sb = Counter()
    finales = Counter()

    orden_rondas = {"WC": 0, "DIV": 1, "CON": 2, "SB": 3}
    for s in range(ITERACIONES):
        tabla = TablaTemporada(nfl_estructura, juegos_reg, resultados[s].tolist(), rnd)
        semillas_por_conf = {}
        for conf in ["AFC", "NFC"]:
            semillas = reconciliar_semillas(tabla.sembrar_conferencia(conf), conf, reales)
            semillas_por_conf[conf] = semillas
            for i, eq in enumerate(semillas):
                playoffs[eq] += 1
                conteo_semillas[eq][i] += 1
                if i < 4:
                    division[eq] += 1

        ratings = dict(zip(equipos, ratings_finales[s].tolist()))
        alcanzo, campeon, final = simular_playoffs(semillas_por_conf, ratings, ajuste_qb, reales, rnd)
        for eq, ronda in alcanzo.items():
            for r in ["DIV", "CON", "SB"]:
                if orden_rondas[ronda] >= orden_rondas[r]:
                    alcanzo_ronda[r][eq] += 1
        campeon_sb[campeon] += 1
        finales[final] += 1

    pct = lambda n: round(n / ITERACIONES * 100, 1)  # noqa: E731

    # 6. standings.json (misma estructura que antes, po_pct ahora con resultados reales)
    print("Calculando probabilidades finales...")
    win_avg = victorias.mean(axis=0)
    datos_standings = []
    for eq in equipos:
        i = indice[eq]
        datos_standings.append({
            "abbr": eq,
            "conf": nfl_estructura[eq]['conf'],
            "div": nfl_estructura[eq]['div'],
            "w": round(float(win_avg[i]), 1),
            "l": round(float(partidos_por_equipo[i] - win_avg[i]), 1),
            "po_pct": pct(playoffs[eq]),
        })
    with open('standings.json', 'w') as f:
        json.dump(datos_standings, f, indent=2)
    print("✅ standings.json generado con éxito.")

    # 7. playoffs.json
    jugados = df_reg.dropna(subset=["result"])
    record = defaultdict(lambda: [0, 0, 0])  # V, D, E
    for row in jugados.itertuples(index=False):
        res = resultado_local(row.result)
        for eq, r in ((row.home_team, res), (row.away_team, 1 - res)):
            record[eq][0 if r == 1 else (1 if r == 0 else 2)] += 1

    datos_equipos = []
    for eq in equipos:
        v, d, e = record[eq]
        datos_equipos.append({
            "abbr": eq,
            "conf": nfl_estructura[eq]["conf"],
            "div": nfl_estructura[eq]["div"],
            "elo": round(float(df_elo.loc[eq, "Elo"]), 1),  # Elo del equipo + ajuste QB
            "elo_base": round(float(elo_base[eq]), 1),
            "qb": df_elo.loc[eq, "QB"],
            "ajuste_qb": round(float(ajuste_qb[eq]), 1),
            "v": v, "d": d, "e": e,
            "playoffs": pct(playoffs[eq]),
            "division": pct(division[eq]),
            "bye": pct(conteo_semillas[eq][0]),
            "semillas": [pct(n) for n in conteo_semillas[eq]],
            "ronda_div": pct(alcanzo_ronda["DIV"][eq]),
            "final_conf": pct(alcanzo_ronda["CON"][eq]),
            "super_bowl": pct(alcanzo_ronda["SB"][eq]),
            "campeon": pct(campeon_sb[eq]),
        })
    datos_equipos.sort(key=lambda d: (-d["campeon"], -d["elo"]))

    partidos = partidos_playoffs_json(df_cal, df_pred)
    if any(p["ronda"] == "SB" and p["jugado"] for p in partidos):
        fase = "finalizada"
    elif partidos or pendientes == 0:
        fase = "playoffs"
    else:
        fase = "temporada_regular"

    validacion, periodo = validar_playoffs(df_hist)
    proxima_semana = int(df_reg.loc[df_reg["result"].isna(), "week"].min()) if pendientes else None

    datos_playoffs = {
        "temporada": TEMPORADA,
        "iteraciones": ITERACIONES,
        "hfa": HFA,
        "fase": fase,
        "proxima_semana": proxima_semana,
        "partidos_reg_pendientes": pendientes,
        "equipos": datos_equipos,
        "bracket_proyectado": bracket_proyectado(conteo_semillas),
        "partidos": partidos,
        "finales_probables": [
            {"afc": afc, "nfc": nfc, "prob": pct(n)} for (afc, nfc), n in finales.most_common(5)
        ],
        "validacion": validacion,
        "validacion_periodo": periodo,
    }
    with open('playoffs.json', 'w', encoding='utf-8') as f:
        json.dump(datos_playoffs, f, ensure_ascii=False, indent=2)
    print("✅ playoffs.json generado con éxito.")
    for d in datos_equipos[:5]:
        print(f"   {d['abbr']:>3}: playoffs {d['playoffs']:5.1f}% · Super Bowl {d['super_bowl']:5.1f}% · campeón {d['campeon']:5.1f}%")

    # 8. Marca de tiempo final del pipeline
    with open('meta.json', 'w') as f:
        json.dump({'last_updated': datetime.now(timezone.utc).isoformat()}, f, indent=2)
    print("✅ meta.json actualizado con la fecha final del pipeline.")


if __name__ == "__main__":
    main()
