"""Pruebas de rachas.py: son funciones puras, no necesitan base de datos."""

from datetime import date, timedelta

from rachas import calcular_rachas, ultimos_7_dias

HOY = date(2026, 12, 9)  # miércoles
TODOS = "1234567"
LUN_MIE_VIE = "135"


def hace(*dias):
    """Fechas de hace N días: hace(0, 1) es {hoy, ayer}."""
    return {HOY - timedelta(days=n) for n in dias}


def test_hoy_es_miercoles():
    # Las pruebas de lunes/miércoles/viernes dependen de esto.
    assert HOY.isoweekday() == 3


def test_racha_con_dias_seguidos():
    assert calcular_rachas(hace(0, 1, 2, 3, 4), TODOS, HOY) == (5, 5)


def test_racha_rota():
    # Faltó hace 2 días: la racha actual empieza después del hueco.
    assert calcular_rachas(hace(0, 1, 3, 4, 5), TODOS, HOY) == (2, 3)


def test_hoy_sin_marcar_no_rompe_la_racha():
    # El día aún no termina, así que se cuenta desde ayer.
    assert calcular_rachas(hace(1, 2, 3), TODOS, HOY) == (3, 3)
    # Pero si ayer tampoco se hizo, la racha ya se rompió.
    assert calcular_rachas(hace(2, 3), TODOS, HOY) == (0, 2)


def test_habito_solo_lunes_miercoles_viernes():
    # Miércoles (hoy), lunes, viernes y el miércoles anterior. Martes, jueves
    # y fines de semana no aplican, así que no rompen la racha.
    hechas = {date(2026, 12, 9), date(2026, 12, 7), date(2026, 12, 4), date(2026, 12, 2)}
    assert calcular_rachas(hechas, LUN_MIE_VIE, HOY) == (4, 4)

    # Una marca en sábado (día que no aplica) no suma.
    assert calcular_rachas(hechas | {date(2026, 12, 5)}, LUN_MIE_VIE, HOY) == (4, 4)

    # Si hoy (miércoles) aún no está marcado, se cuenta desde el lunes.
    assert calcular_rachas(hechas - {HOY}, LUN_MIE_VIE, HOY) == (3, 3)


def test_mejor_racha():
    # Hace unos días hubo 6 seguidos; ahora van 2.
    hechas = hace(0, 1) | hace(10, 11, 12, 13, 14, 15)
    assert calcular_rachas(hechas, TODOS, HOY) == (2, 6)


def test_sin_registros():
    assert calcular_rachas(set(), TODOS, HOY) == (0, 0)


def test_ultimos_7_dias():
    hechas = {date(2026, 12, 4), date(2026, 12, 9)}  # viernes y miércoles (hoy)
    estados = [estado for _, estado in ultimos_7_dias(hechas, LUN_MIE_VIE, HOY)]
    assert estados == [
        "no_aplica",  # jueves 3
        "hecho",      # viernes 4
        "no_aplica",  # sábado 5
        "no_aplica",  # domingo 6
        "no_hecho",   # lunes 7
        "no_aplica",  # martes 8
        "hecho",      # miércoles 9 (hoy)
    ]
