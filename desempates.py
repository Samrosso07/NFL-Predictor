"""
desempates.py

Reglas de desempate de la NFL para ordenar cada división y sembrar los
playoffs (semillas 1-7 por conferencia) a partir de los resultados de una
temporada (real o simulada).

Pasos implementados, en el orden oficial:

  División (equipos de la misma división):
    1. Enfrentamiento directo (% entre los empatados)
    2. Récord dentro de la división
    3. Récord en juegos comunes
    4. Récord dentro de la conferencia
    5. Fuerza de victoria (SOV)
    6. Fuerza de calendario (SOS)

  Comodines / siembra (equipos de distintas divisiones):
    1. Enfrentamiento directo (2 equipos: solo si se enfrentaron;
       3+ equipos: solo si uno barrió o fue barrido por todos)
    2. Récord dentro de la conferencia
    3. Récord en juegos comunes (mínimo 4)
    4. Fuerza de victoria (SOV)
    5. Fuerza de calendario (SOS)

Si algún paso elimina equipos pero quedan 2 o más empatados, el proceso se
reinicia desde el paso 1 con los que quedan (regla oficial). Los pasos
basados en puntos anotados/permitidos se omiten: si después de SOS sigue el
empate, se resuelve por sorteo.
"""

import random

EPS = 1e-9


def _pct(puntos, juegos):
    return puntos / juegos if juegos else 0.0


class TablaTemporada:
    """Récords de una temporada y reglas de desempate sobre ellos.

    estructura: {equipo: {"conf": "AFC", "div": "East"}, ...}
    juegos:     lista de (local, visita)
    resultados: lista con el resultado del LOCAL en cada juego
                (1 = ganó, 0 = perdió, 0.5 = empate)
    """

    def __init__(self, estructura, juegos, resultados, rng=None):
        self.estructura = estructura
        self.rng = rng or random.Random()
        equipos = list(estructura)

        self.puntos = dict.fromkeys(equipos, 0.0)    # victorias + 0.5 * empates
        self.juegos = dict.fromkeys(equipos, 0)
        self.div_puntos = dict.fromkeys(equipos, 0.0)
        self.div_juegos = dict.fromkeys(equipos, 0)
        self.conf_puntos = dict.fromkeys(equipos, 0.0)
        self.conf_juegos = dict.fromkeys(equipos, 0)
        # vs[a][b] = [puntos de a contra b, juegos entre a y b]
        self.vs = {eq: {} for eq in equipos}
        # Para SOV: lista de rivales a los que venció (con repetición)
        self.vencidos = {eq: [] for eq in equipos}
        self.rivales = {eq: [] for eq in equipos}

        for (local, visita), res in zip(juegos, resultados):
            res_visita = 1.0 - res
            misma_conf = estructura[local]["conf"] == estructura[visita]["conf"]
            misma_div = misma_conf and estructura[local]["div"] == estructura[visita]["div"]

            for eq, rival, r in ((local, visita, res), (visita, local, res_visita)):
                self.puntos[eq] += r
                self.juegos[eq] += 1
                if misma_conf:
                    self.conf_puntos[eq] += r
                    self.conf_juegos[eq] += 1
                if misma_div:
                    self.div_puntos[eq] += r
                    self.div_juegos[eq] += 1
                registro = self.vs[eq].setdefault(rival, [0.0, 0])
                registro[0] += r
                registro[1] += 1
                self.rivales[eq].append(rival)
                if r == 1.0:
                    self.vencidos[eq].append(rival)

        self.wp = {eq: _pct(self.puntos[eq], self.juegos[eq]) for eq in equipos}

    # ------------------------------------------------------------------
    # Criterios: cada uno devuelve {equipo: valor} (mayor es mejor) o None
    # si el criterio no aplica a este grupo.
    # ------------------------------------------------------------------
    def _h2h(self, grupo):
        valores = {}
        for eq in grupo:
            puntos = juegos = 0
            for rival in grupo:
                if rival != eq and rival in self.vs[eq]:
                    p, j = self.vs[eq][rival]
                    puntos += p
                    juegos += j
            valores[eq] = _pct(puntos, juegos)
        return valores

    def _h2h_si_jugaron(self, grupo):
        a, b = grupo
        if b not in self.vs[a]:
            return None
        return self._h2h(grupo)

    def _h2h_barrida(self, grupo):
        valores = {}
        for eq in grupo:
            otros = [r for r in grupo if r != eq]
            jugo_con_todos = all(r in self.vs[eq] for r in otros)
            if jugo_con_todos and all(self.vs[eq][r][0] == self.vs[eq][r][1] for r in otros):
                valores[eq] = 2  # barrió a todos
            elif jugo_con_todos and all(self.vs[eq][r][0] == 0 for r in otros):
                valores[eq] = 0  # perdió con todos
            else:
                valores[eq] = 1
        return valores

    def _div(self, grupo):
        return {eq: _pct(self.div_puntos[eq], self.div_juegos[eq]) for eq in grupo}

    def _conf(self, grupo):
        return {eq: _pct(self.conf_puntos[eq], self.conf_juegos[eq]) for eq in grupo}

    def _comunes(self, grupo, minimo):
        comunes = set.intersection(*(set(self.vs[eq]) for eq in grupo)) - set(grupo)
        valores = {}
        for eq in grupo:
            puntos = sum(self.vs[eq][r][0] for r in comunes)
            juegos = sum(self.vs[eq][r][1] for r in comunes)
            if juegos < minimo:
                return None
            valores[eq] = _pct(puntos, juegos)
        return valores

    def _sov(self, grupo):
        return {eq: sum(self.wp[r] for r in self.vencidos[eq]) / len(self.vencidos[eq])
                if self.vencidos[eq] else 0.0 for eq in grupo}

    def _sos(self, grupo):
        return {eq: sum(self.wp[r] for r in self.rivales[eq]) / len(self.rivales[eq])
                if self.rivales[eq] else 0.0 for eq in grupo}

    # ------------------------------------------------------------------
    # Motor genérico
    # ------------------------------------------------------------------
    def _aplicar(self, grupo, criterios, reiniciar):
        for criterio in criterios:
            valores = criterio(grupo)
            if valores is None:
                continue
            mejor = max(valores.values())
            quedan = [eq for eq in grupo if valores[eq] >= mejor - EPS]
            if len(quedan) == 1:
                return quedan[0]
            if len(quedan) < len(grupo):
                return reiniciar(quedan)
        return self.rng.choice(sorted(grupo))  # sorteo

    def _mejor(self, grupo, desempate):
        mejor_wp = max(self.wp[eq] for eq in grupo)
        empatados = [eq for eq in grupo if self.wp[eq] >= mejor_wp - EPS]
        if len(empatados) == 1:
            return empatados[0]
        return desempate(empatados)

    def _desempate_division(self, grupo):
        criterios = [
            self._h2h,
            self._div,
            lambda g: self._comunes(g, minimo=0),
            self._conf,
            self._sov,
            self._sos,
        ]
        return self._aplicar(grupo, criterios, self._desempate_division)

    def _desempate_conferencia(self, grupo):
        h2h = self._h2h_si_jugaron if len(grupo) == 2 else self._h2h_barrida
        criterios = [
            h2h,
            self._conf,
            lambda g: self._comunes(g, minimo=4),
            self._sov,
            self._sos,
        ]
        return self._aplicar(grupo, criterios, self._desempate_conferencia)

    def _ordenar(self, equipos, desempate):
        restantes = list(equipos)
        orden = []
        while restantes:
            mejor = self._mejor(restantes, desempate)
            orden.append(mejor)
            restantes.remove(mejor)
        return orden

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------
    def ordenar_division(self, conf, div):
        equipos = [eq for eq, d in self.estructura.items() if d["conf"] == conf and d["div"] == div]
        return self._ordenar(equipos, self._desempate_division)

    def sembrar_conferencia(self, conf, cupos_comodin=3):
        """Devuelve la lista de semillas [1, 2, ..., 7] de la conferencia."""
        divisiones = sorted({d["div"] for d in self.estructura.values() if d["conf"] == conf})
        ordenes = {div: self.ordenar_division(conf, div) for div in divisiones}

        campeones = [orden[0] for orden in ordenes.values()]
        semillas = self._ordenar(campeones, self._desempate_conferencia)

        # Comodines: en cada vuelta compite solo el mejor equipo restante de
        # cada división (regla oficial), y se repite hasta llenar los cupos.
        colas = {div: orden[1:] for div, orden in ordenes.items()}
        for _ in range(cupos_comodin):
            candidatos = [cola[0] for cola in colas.values() if cola]
            elegido = self._mejor(candidatos, self._desempate_conferencia)
            semillas.append(elegido)
            colas[self.estructura[elegido]["div"]].remove(elegido)

        return semillas
