"""
Resumen del año en curso: cuántas cagadas lleva el usuario, su promedio
diario, la proyección al cierre y la comparación con el año anterior.

Un día cuenta según la fecha local (TIME_ZONE) de hora_inicio_cagada,
igual que la racha. Lo usan la landing y la analítica.
"""

import calendar
from datetime import date

from django.db.models import Count
from django.db.models.functions import ExtractMonth
from django.utils import timezone

from .rachas import dias_con_cagadas


def _misma_fecha_anio_anterior(hoy):
    """El mismo día del año anterior (el 29 de febrero pasa a ser el 28)."""

    try:
        return hoy.replace(year=hoy.year - 1)
    except ValueError:
        return date(hoy.year - 1, 2, 28)


def _cagadas_entre(cagadas, inicio, fin):
    """Cagadas con fecha local entre inicio y fin, ambos incluidos."""

    return cagadas.filter(
        hora_inicio_cagada__date__range=(
            inicio,
            fin
        )
    )


def _por_mes(cagadas_anio, hoy):
    """
    Los 12 meses del año con su cantidad de cagadas.
    'es_futuro' marca los meses que aún no han llegado.
    """

    cantidades = dict(
        cagadas_anio
        .annotate(
            mes=ExtractMonth('hora_inicio_cagada')
        )
        .values('mes')
        .annotate(
            cantidad=Count('id')
        )
        .values_list(
            'mes',
            'cantidad'
        )
    )

    return [
        {
            'mes': date(hoy.year, mes, 1),
            'cantidad': cantidades.get(mes, 0),
            'es_actual': mes == hoy.month,
            'es_futuro': mes > hoy.month,
        }
        for mes in range(1, 13)
    ]


def _comparacion_anio_anterior(cagadas, hoy, total):
    """
    Cagadas del año anterior hasta la misma fecha, y la diferencia en %.
    None si el año anterior no tiene ninguna cagada.
    """

    anio_anterior = hoy.year - 1

    total_anio_anterior = _cagadas_entre(
        cagadas,
        date(anio_anterior, 1, 1),
        date(anio_anterior, 12, 31)
    ).count()

    if not total_anio_anterior:
        return None

    misma_fecha = _cagadas_entre(
        cagadas,
        date(anio_anterior, 1, 1),
        _misma_fecha_anio_anterior(hoy)
    ).count()

    if misma_fecha:
        diferencia = round(
            (total - misma_fecha) / misma_fecha * 100
        )
    else:
        # El año pasado empezó a registrar más tarde: no hay con qué comparar
        diferencia = None

    return {
        'anio': anio_anterior,
        'total': total_anio_anterior,
        'misma_fecha': misma_fecha,
        'diferencia': diferencia,
    }


def resumen_anual(cagadas, hoy=None):
    """
    Todo lo que necesitan la landing y la analítica sobre el año en curso.

    Los días transcurridos incluyen hoy (el 1 de enero ya es 1 día),
    así que el promedio nunca divide entre cero.
    """

    if hoy is None:
        hoy = timezone.localdate()

    anio = hoy.year

    cagadas_anio = _cagadas_entre(
        cagadas,
        date(anio, 1, 1),
        hoy
    )

    total = cagadas_anio.count()

    dias_del_anio = 366 if calendar.isleap(anio) else 365

    dias_transcurridos = hoy.timetuple().tm_yday

    promedio_diario = total / dias_transcurridos

    dias_activos = len(
        dias_con_cagadas(cagadas_anio)
    )

    por_mes = _por_mes(
        cagadas_anio,
        hoy
    )

    # Mes con más cagadas (en un empate, el más reciente)
    mes_record = max(
        (
            mes
            for mes in por_mes
            if mes['cantidad']
        ),
        key=lambda mes: (mes['cantidad'], mes['mes']),
        default=None
    )

    return {
        'anio': anio,
        'total': total,
        'dias_transcurridos': dias_transcurridos,
        'dias_del_anio': dias_del_anio,
        'progreso_anio': round(
            dias_transcurridos / dias_del_anio * 100
        ),
        'promedio_diario': promedio_diario,
        'proyeccion': round(
            promedio_diario * dias_del_anio
        ),
        'dias_activos': dias_activos,
        'porcentaje_dias_activos': round(
            dias_activos / dias_transcurridos * 100
        ),
        'por_mes': por_mes,
        'maximo_mes': max(
            mes['cantidad']
            for mes in por_mes
        ),
        'mes_record': mes_record,
        'anio_anterior': _comparacion_anio_anterior(
            cagadas,
            hoy,
            total
        ),
    }
