"""
Exporta el historial completo de rating Elo de cada equipo, partido a
partido, a lo largo de todas las temporadas disponibles.

Genera team_ratings.json, que consume la pestaña "Evolución de Rating"
de la interfaz (Mejora 3 - Fase H).

El rating que se grafica es el Elo del equipo + el ajuste por el QB que fue
titular en ese partido, así que se ven las caídas cuando juega un suplente.

Corre este script desde la raíz de tu proyecto (NFL-Predictor/),
con el entorno venv311 activado.
"""
import pandas as pd
import json

df = pd.read_csv('data/nfl_historico_con_elo.csv')
df = df.sort_values(by=['season', 'week'])

equipos = sorted(set(df['home_team']) | set(df['away_team']))

historial_por_equipo = {}

for equipo in equipos:
    registros = []

    # Partidos donde el equipo fue local
    locales = df[df['home_team'] == equipo][['season', 'week', 'elo_local_post', 'ajuste_qb_local', 'home_qb_name']]
    locales.columns = ['season', 'week', 'elo', 'ajuste', 'qb']

    # Partidos donde el equipo fue visitante
    visitas = df[df['away_team'] == equipo][['season', 'week', 'elo_visita_post', 'ajuste_qb_visita', 'away_qb_name']]
    visitas.columns = ['season', 'week', 'elo', 'ajuste', 'qb']

    combinado = pd.concat([locales, visitas]).sort_values(by=['season', 'week'])

    for _, row in combinado.iterrows():
        registros.append({
            'season': int(row['season']),
            'week': int(row['week']),
            'elo': round(float(row['elo'] + row['ajuste']), 1),
            'qb': row['qb'] if pd.notna(row['qb']) else None,
            'ajuste': int(round(row['ajuste'])),
        })

    historial_por_equipo[equipo] = registros

with open('team_ratings.json', 'w', encoding='utf-8') as f:
    # Un registro por línea: archivo compacto pero con diffs legibles en git
    lineas = []
    for equipo, registros in historial_por_equipo.items():
        filas = ',\n    '.join(json.dumps(r, ensure_ascii=False) for r in registros)
        lineas.append(f'  {json.dumps(equipo)}: [\n    {filas}\n  ]')
    f.write('{\n' + ',\n'.join(lineas) + '\n}\n')

print(f"team_ratings.json generado con {len(historial_por_equipo)} equipos")