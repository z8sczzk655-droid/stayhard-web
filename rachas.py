"""Cálculo de rachas y de la cuadrícula semanal de un hábito.

Son funciones puras: reciben fechas y regresan números o listas, sin tocar la
base de datos. Por eso se pueden probar solas (ver tests/test_rachas.py).

Los días de la semana van del 1 (lunes) al 7 (domingo), igual que
date.isoweekday() y que la columna habitos.dias ("135" = lunes, miércoles
y viernes).
"""

from datetime import timedelta

UN_DIA = timedelta(days=1)


def calcular_rachas(fechas_hechas, dias_aplicables, hoy):
    """Regresa (racha_actual, mejor_racha) de un hábito.

    fechas_hechas:   fechas (date) en que el hábito se marcó como hecho
    dias_aplicables: días de la semana en que aplica, por ejemplo "135"
    hoy:             la fecha de hoy (llega como parámetro para poder probarla)
    """
    dias = {int(d) for d in dias_aplicables}

    # Solo cuentan los días en que el hábito aplica, y nada en el futuro.
    hechas = {f for f in fechas_hechas if f <= hoy and f.isoweekday() in dias}
    if not hechas:
        return 0, 0

    # Racha actual: contamos hacia atrás desde hoy. Si hoy aún no está
    # marcado, empezamos desde ayer: la racha no se rompe hasta que termina el día.
    dia = hoy if hoy in hechas else hoy - UN_DIA
    actual = 0
    while True:
        if dia.isoweekday() in dias:  # los días que no aplican se saltan
            if dia not in hechas:
                break
            actual += 1
        dia -= UN_DIA

    # Mejor racha: recorremos el historial desde el primer día marcado hasta hoy.
    mejor = seguidos = 0
    dia = min(hechas)
    while dia <= hoy:
        if dia.isoweekday() in dias:
            seguidos = seguidos + 1 if dia in hechas else 0
            mejor = max(mejor, seguidos)
        dia += UN_DIA

    return actual, mejor


def ultimos_7_dias(fechas_hechas, dias_aplicables, hoy):
    """Estado de cada uno de los últimos 7 días, del más antiguo a hoy.

    Regresa una lista de (fecha, estado), donde estado es "hecho",
    "no_hecho" o "no_aplica" (ese día de la semana el hábito no toca).
    """
    dias = {int(d) for d in dias_aplicables}
    hechas = set(fechas_hechas)

    semana = []
    for atras in range(6, -1, -1):
        dia = hoy - timedelta(days=atras)
        if dia.isoweekday() not in dias:
            estado = "no_aplica"
        elif dia in hechas:
            estado = "hecho"
        else:
            estado = "no_hecho"
        semana.append((dia, estado))
    return semana
