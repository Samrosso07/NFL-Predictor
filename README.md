# NFL Elo Predictor 2026
 
> Modelo de predicción de la temporada NFL 2026 y sus playoffs (enero-febrero
> 2027) usando un sistema de rating Elo entrenado con 21 años de datos
> históricos, con simulación Monte Carlo del bracket completo y actualización
> automática diaria (cada 2 horas los domingos).
 
🔗 **[Ver demo en vivo](tu-link-aquí)**
 
## Qué hace
 
Este proyecto predice los resultados de la temporada NFL 2026 partido por
partido, proyecta la tabla de posiciones final, estima la probabilidad de
cada equipo de llegar a playoffs, de avanzar en cada ronda y de ganar el
Super Bowl, y predice cada partido de playoffs en cuanto se conoce el
emparejamiento — todo actualizado automáticamente cada día conforme se
juegan los partidos reales.
 
## Metodología
 
### Sistema de rating Elo
 
Cada equipo tiene un rating numérico que representa su fuerza en un momento
dado. Se actualiza después de cada partido según qué tan sorprendente fue el
resultado — el mismo enfoque que usó FiveThirtyEight para NFL.
 
- **Rating inicial:** 1500
- **K-factor:** 20
- **Ventaja de local (HFA):** 65 puntos
- **Sede neutral:** sin ventaja de local (Super Bowl y partidos internacionales)
- **Regresión a la media entre temporadas:** 2/3 del rating anterior + 1/3 de 1500
- **Rating actual:** el Elo se sigue actualizando con cada partido jugado de
  2026 (temporada regular y playoffs), así que los partidos por jugar se
  predicen con el nivel actual de cada equipo, no con el de pretemporada
- **Ajuste por QB titular:** antes de cada partido, el rating de cada equipo
  se ajusta según la calidad del QB que va a ser titular (ver abajo)
- **Ajuste por margen de victoria:** el cambio de rating se escala según qué
  tan grande fue el margen de la victoria (un multiplicador logarítmico sobre
  la diferencia de puntos), en vez de tratar por igual una victoria por 1
  punto y una por 30
### Ajuste por QB titular

El Elo de un equipo no sabe quién juega de QB: si el titular se lesiona, el
modelo sigue esperando lo mismo. Al medirlo en 2006-2025, los equipos con un
QB distinto al habitual ganaron ~13 puntos porcentuales menos de lo que el
Elo esperaba. Para corregirlo:

- Cada QB tiene su propio rating: el promedio móvil (peso 0.1 al último
  partido, ≈ últimos 10) de su **VALUE** por partido, una fórmula basada en la
  que publicó FiveThirtyEight:
  `−2.2·intentos + 3.7·completos + yardas/5 + 11.3·TD − 14.1·INT − 8·capturas
  − 1.1·acarreos + 0.6·yardas por tierra + 15.9·TD por tierra`
- Un QB sin historial empieza en 14 (el VALUE promedio de un debutante)
- **Ajuste = 3 × (rating del QB titular − rating del QB titular promedio de la
  liga)** en puntos Elo. Ej.: Brock Purdy ≈ +104, un debutante ≈ −90
- La probabilidad usa Elo + ajuste, y el Elo del equipo se actualiza con esa
  probabilidad: perder con el suplente castiga menos porque era más esperable
- El ajuste también captura los fichajes de QB: un QB que llega con historial
  en otro equipo trae su rating
- Para partidos futuros el titular es, en este orden: el de
  `data/qb_titulares_manual.csv` (opcional, para lesiones que nflverse aún no
  refleja), el proyectado por nflverse, o el último titular del equipo

Los dos parámetros (3 puntos Elo por punto de VALUE y peso 0.1) se eligieron
minimizando el Brier en 2006-2019 y se comprobaron en 2020-2025, temporadas
que no se usaron para elegirlos:

| Brier (menor es mejor) | 2006-2019 (ajuste) | 2020-2025 (prueba) |
|---|---|---|
| Elo sin ajuste por QB | 0.2257 | 0.2303 |
| Elo con ajuste por QB | 0.2189 | 0.2204 |

Mejora el Brier en las 20 temporadas de 2006 a 2025. En playoffs la
evidencia es mixta: con 232 partidos, empeora en 2006-2019 (0.230 → 0.233)
y mejora en 2020-2025 (0.222 → 0.219).

### Simulación Monte Carlo: temporada y playoffs

El resto de la temporada y los playoffs completos se simulan 10,000 veces:

- Los partidos ya jugados usan su **resultado real**; solo se simulan los que
  faltan, según la probabilidad Elo, y los ratings se actualizan dentro de
  cada simulación conforme avanza esa temporada simulada
- Al final de la temporada regular se siembra cada conferencia (1-7: 4
  campeones de división + 3 wild cards) con las **reglas de desempate de la
  NFL** (`desempates.py`): enfrentamiento directo, récord divisional, juegos
  comunes, récord de conferencia, fuerza de victoria y fuerza de calendario.
  Validado contra 2005-2025: reproduce los emparejamientos reales de Wild
  Card en las 42 conferencias-temporada
- Luego se juega el bracket: la semilla #1 descansa; Wild Card 2v7, 3v6,
  4v5; en Divisional la mejor semilla que queda recibe a la peor; final de
  conferencia; Super Bowl en sede neutral
- En cuanto nflverse publica los partidos reales de playoffs, se usan esos
  emparejamientos (y sus resultados, si ya se jugaron)
- Resultado: % de simulaciones en que cada equipo clasifica, gana su
  división, obtiene la semilla #1, llega a cada ronda y gana el Super Bowl

**Nota de metodología:** los pasos de desempate basados en puntos anotados y
permitidos no están implementados; si el empate sigue después de la fuerza
de calendario se resuelve por sorteo (caso muy poco frecuente).

## Resultados de validación

Probado retrospectivamente contra temporadas ya jugadas (precisión = % de
partidos en que ganó el favorito del modelo; Brier: 0 es perfecto, 0.25 es
lanzar una moneda):

| Partidos (2005-2025) | Juegos | Precisión | Brier |
|---|---|---|---|
| Temporada regular | 5441 | 64.9% | 0.219 |
| Todos los playoffs | 243 | 63.4% | 0.230 |
| Wild Card | 96 | 58.3% | 0.232 |
| Divisional | 84 | 69.0% | 0.225 |
| Campeonato de Conferencia | 42 | 71.4% | 0.208 |
| Super Bowl | 21 | 47.6% | 0.284 |

- Con ajuste por QB. Sin él: temporada regular 61.9% (Brier 0.227), playoffs
  61.3% (Brier 0.230)
- Precisión temporada 2025: **64.44%**
- Referencia: las casas de apuestas (moneyline de cierre, 2006-2025) aciertan
  66.4% con Brier 0.211
- `03_modelo_elo.py` imprime estas métricas actualizadas en cada corrida

## Funcionalidades de la interfaz
 
- Calendario semanal que distingue partidos ya jugados (marcador real + ✓/✗
  según si el modelo acertó) de partidos futuros (probabilidad de victoria)
- Tabla de posiciones proyectada, agrupada por conferencia y división, con
  probabilidad de playoffs por equipo
- Gráfica de evolución del rating Elo de cada equipo a lo largo de 21
  temporadas (incluye la temporada en curso y el ajuste por el QB titular de
  cada partido: se ven las caídas cuando juega un suplente)
- Pestaña **Playoffs**: partidos oficiales de playoffs con su predicción (y
  ✓/✗ cuando ya se jugaron), bracket proyectado, probabilidad de avanzar por
  ronda y de ser campeón, QB titular de cada equipo con su ajuste, Super Bowl más probables, calculadora de
  enfrentamientos (local / visita / sede neutral) y validación histórica del
  modelo en playoffs
- Fecha de "última actualización" visible
- Tema claro/oscuro
## Actualización automática
 
El pipeline completo — refrescar datos, recalcular el modelo Elo, generar
predicciones y exportar los archivos de la interfaz — corre automáticamente
vía GitHub Actions, sin intervención manual: de lunes a sábado una vez al día
(8:00 AM hora Colombia) y los domingos cada 2 horas, de 12:00 AM a 10:00 PM.
También se puede lanzar a mano desde la pestaña "Actions". El sitio en GitHub
Pages se redespliega solo cada vez que el pipeline actualiza los datos.
 
## Stack técnico
 
- **Python** (pandas, numpy) para el modelo, la validación y las
  simulaciones
- **Datos:** calendario, resultados y QB titulares de
  [nflverse](https://github.com/nflverse/nfldata) (`games.csv`) y
  estadísticas por jugador de
  [nflverse-data](https://github.com/nflverse/nflverse-data) (`stats_player`),
  leídos directo desde GitHub
- **HTML / CSS / JavaScript + Chart.js** para la interfaz
- **GitHub Actions** para la actualización automática
- **GitHub Pages** para el despliegue
## Limitaciones y trabajo futuro
 
- Del plantel solo se modela el QB: lesiones y fichajes de otras posiciones
  no se incorporan
- El QB de partidos a más de una semana se asume igual al último titular, salvo
  que lo cambies en `data/qb_titulares_manual.csv`
- Los desempates omiten los pasos basados en puntos (se resuelven por sorteo)
- **Trabajo futuro:** índice de lesiones del resto del plantel (reportes de
  lesiones + % de snaps de cada jugador) y cerrar la distancia con las líneas
  de apuestas (Brier 0.211)
## Cómo correrlo localmente
 
1. Clona este repositorio
2. Crea un entorno virtual con **Python 3.11** (versiones más recientes
   tienen problemas de compatibilidad con las dependencias del proyecto)
3. Instala las dependencias: `pip install -r requirements.txt`
4. Corre el pipeline en orden (el mismo que usa GitHub Actions):
   `01_exploracion_datos.py` → `02_limpieza_datos.py` → `03_modelo_elo.py` →
   `04_predicciones_2026.py` → `exportar_datos_interfaz.py` →
   `exportar_historial_elo.py` → `montecarlo.py`
5. Sirve la carpeta de la interfaz con un servidor local (por ejemplo,
   `python -m http.server`) y ábrela en el navegador