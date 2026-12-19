"""
Textos y medidores de la sección «Tú» de la página Salud.

Convierte el resultado de comparar_con_referencia() (salud.py) en una
tarjeta por métrica, ya lista para pintar: así la plantilla no hace cuentas.
Las posiciones de los medidores van en % (0-100) del ancho de la barra.
"""

from django.utils import formats

from apps.cagadas.colores import FAMILIAS_COLOR
from apps.core.templatetags.formato import duracion as formato_duracion

from .referencias import (
    DIAS_SIN_CAGAR_MAXIMO,
    DURACION_MAXIMA_RECOMENDADA,
    FRECUENCIA_MAXIMA_DIA,
    FRECUENCIA_MINIMA_SEMANA,
    PORCENTAJE_ROMA,
)
from .salud import (
    ATENCION,
    BIEN,
    FUERA,
    INFO,
    SIN_DATOS,
)


OPCIONES_VENTANA = [
    ('30', 'Últimos 30 días'),
    ('90', 'Últimos 90 días'),
    ('todo', 'Todo'),
]

ETIQUETAS_ESTADO = {
    BIEN: '✅ Bien',
    ATENCION: '⚠️ Atención',
    FUERA: '🔴 Fuera de lo normal',
    SIN_DATOS: '⏳ Faltan datos',
    INFO: 'ℹ️ Informativo',
}

# Orden del resumen de arriba
ORDEN_ESTADOS = [BIEN, ATENCION, FUERA, SIN_DATOS]

# Final de la escala de cada medidor (el valor del usuario se corta ahí)
ESCALA_FRECUENCIA = 28        # cagadas por semana (4 al día)
ESCALA_DURACION = 20          # minutos
ESCALA_DIAS_SIN = 10          # días

# Lo que puede significar cada color de alerta
SIGNIFICADO_ALERTA = {
    'rojo': 'puede ser sangre',
    'negro': 'puede ser sangre',
    'claro': 'puede ser falta de bilis',
}


# =========================================================
# UTILIDADES
# =========================================================

def _numero(valor, decimales=1):
    """Número con la coma del idioma («2,5»); sin decimales si es entero."""

    if float(valor).is_integer():
        return str(int(valor))

    return formats.number_format(round(valor, decimales), decimales)


def _plural(cantidad, singular, plural):

    return singular if cantidad == 1 else plural


def _posicion(valor, escala):
    """Posición (0-100) de `valor` en una escala de 0 a `escala`."""

    return round(
        min(max(valor, 0), escala) / escala * 100,
        1
    )


def _medidor(valor, desde, hasta, escala, minimo, maximo):
    """Barra con la franja normal (`desde`-`hasta`) y la marca del usuario."""

    return {
        'desde': _posicion(desde, escala),
        'hasta': _posicion(hasta, escala),
        'marca': _posicion(valor, escala),
        'minimo': minimo,
        'maximo': maximo,
    }


def _tarjeta(clave, icono, titulo, metrica, referencia):

    estado = metrica['estado']

    tarjeta = {
        'clave': clave,
        'icono': icono,
        'titulo': titulo,
        'estado': estado,
        'etiqueta_estado': ETIQUETAS_ESTADO[estado],
        'referencia': referencia,
        'valor': '',
        'detalle': '',
        'nota': '',
        'medidor': None,
        'reparto': None,
    }

    if estado == SIN_DATOS:
        tarjeta['valor'] = 'Aún no'
        faltan = metrica['faltan']

        tarjeta['detalle'] = (
            f'{_plural(faltan, "Falta", "Faltan")} {faltan} '
            f'{_unidad(metrica)} para calcularlo.'
        )

    return tarjeta


# Singular de las unidades de `faltan` (salud.py las da en plural)
SINGULARES = {
    'días': 'día',
    'cagadas': 'cagada',
}


def _unidad(metrica):

    if metrica['faltan'] == 1:
        return SINGULARES[metrica['unidad']]

    return metrica['unidad']


# =========================================================
# UNA TARJETA POR MÉTRICA
# =========================================================

def _tarjeta_frecuencia(metrica):

    tarjeta = _tarjeta(
        'frecuencia',
        '📅',
        'Frecuencia',
        metrica,
        f'Lo normal: de {FRECUENCIA_MINIMA_SEMANA} a la semana '
        f'a {FRECUENCIA_MAXIMA_DIA} al día'
    )

    if metrica['estado'] == SIN_DATOS:
        return tarjeta

    tarjeta['valor'] = f'{_numero(metrica["por_semana"])} a la semana'

    if metrica['pocas']:
        tarjeta['detalle'] = (
            f'Menos de {FRECUENCIA_MINIMA_SEMANA} a la semana: '
            'puede ser estreñimiento.'
        )

    elif metrica['muchas']:
        tarjeta['detalle'] = (
            f'Más de {FRECUENCIA_MAXIMA_DIA} al día: '
            'vas más de lo habitual.'
        )

    elif metrica['estado'] == ATENCION:
        tarjeta['detalle'] = 'Dentro de lo normal, pero cerca del límite.'

    else:
        tarjeta['detalle'] = 'Dentro de lo normal.'

    tarjeta['nota'] = f'Unas {_numero(metrica["por_dia"])} al día.'

    tarjeta['medidor'] = _medidor(
        metrica['por_semana'],
        FRECUENCIA_MINIMA_SEMANA,
        FRECUENCIA_MAXIMA_DIA * 7,
        ESCALA_FRECUENCIA,
        '0',
        f'{ESCALA_FRECUENCIA}/sem'
    )

    return tarjeta


def _tarjeta_duracion(metrica):

    maximo = int(DURACION_MAXIMA_RECOMENDADA.total_seconds() // 60)

    tarjeta = _tarjeta(
        'duracion',
        '⏱️',
        'Duración',
        metrica,
        f'Lo normal: unos 5 min, máximo {maximo} min'
    )

    if metrica['estado'] == SIN_DATOS:
        return tarjeta

    tarjeta['valor'] = f'{formato_duracion(metrica["promedio"])} de media'

    if metrica['estado'] == FUERA:
        tarjeta['detalle'] = (
            f'De media pasas de {maximo} min: '
            'favorece las hemorroides.'
        )

    elif metrica['estado'] == ATENCION:
        tarjeta['detalle'] = (
            f'La media está bien, pero muchas pasan de {maximo} min.'
        )

    else:
        tarjeta['detalle'] = 'Dentro de lo normal.'

    largas = metrica['largas']

    tarjeta['nota'] = (
        f'{largas} {_plural(largas, "pasó", "pasaron")} de {maximo} min '
        f'({metrica["porcentaje_largas"]} %).'
    )

    tarjeta['medidor'] = _medidor(
        metrica['promedio'].total_seconds() / 60,
        0,
        maximo,
        ESCALA_DURACION,
        '0',
        f'{ESCALA_DURACION} min'
    )

    return tarjeta


def _tarjeta_consistencia(metrica):

    tarjeta = _tarjeta(
        'consistencia',
        '✅',
        'Consistencia',
        metrica,
        f'Lo normal: casi siempre «Normal»; dura o líquida en menos del '
        f'{PORCENTAJE_ROMA} %'
    )

    con_dato = metrica.get('con_dato', 0)
    total = metrica.get('total', 0)

    if total:
        tarjeta['nota'] = (
            f'Basado en {con_dato} de tus {total} '
            f'{_plural(total, "cagada", "cagadas")}: las demás no tienen '
            'respuesta en «¿Cómo salió?».'
        )

    if con_dato == total:
        tarjeta['nota'] = ''

    if metrica['estado'] == SIN_DATOS:
        tarjeta['detalle'] += ' Responde «¿Cómo salió?» al registrar.'
        return tarjeta

    tarjeta['valor'] = f'{metrica["porcentaje_normal"]} % normal'

    if metrica['estrenimiento'] and metrica['diarrea']:
        tarjeta['detalle'] = (
            'Muchas duras y muchas líquidas: se alternan '
            'estreñimiento y diarrea.'
        )

    elif metrica['estrenimiento']:
        tarjeta['detalle'] = (
            f'Dura en más del {PORCENTAJE_ROMA} %: '
            'señal de estreñimiento.'
        )

    elif metrica['diarrea']:
        tarjeta['detalle'] = (
            f'Líquida en más del {PORCENTAJE_ROMA} %: '
            'señal de diarrea.'
        )

    elif metrica['estado'] == ATENCION:
        tarjeta['detalle'] = 'Menos de la mitad salen normales.'

    else:
        tarjeta['detalle'] = 'Dentro de lo normal.'

    tarjeta['reparto'] = [
        {
            'clase': f'consistencia-{item["valor"]}',
            'nombre': item['nombre'],
            'porcentaje': item['porcentaje'],
        }
        for item in metrica['reparto']
    ]

    return tarjeta


def _tarjeta_dias_sin(metrica):

    tarjeta = _tarjeta(
        'dias_sin',
        '⏳',
        'Días sin cagar',
        metrica,
        f'Lo normal: no más de {DIAS_SIN_CAGAR_MAXIMO} seguidos'
    )

    if metrica['estado'] == SIN_DATOS:
        return tarjeta

    mayor = metrica['mayor']
    actual = metrica['actual']

    tarjeta['valor'] = (
        f'{mayor} {_plural(mayor, "día", "días")} como máximo'
    )

    if metrica['estado'] == FUERA:
        tarjeta['detalle'] = (
            f'Más de {DIAS_SIN_CAGAR_MAXIMO} días seguidos sin ir: '
            'puede ser estreñimiento.'
        )

    elif metrica['estado'] == ATENCION:
        tarjeta['detalle'] = 'Justo en el límite.'

    else:
        tarjeta['detalle'] = 'Dentro de lo normal.'

    if actual == 0:
        tarjeta['nota'] = 'Hoy ya fuiste.'
    else:
        tarjeta['nota'] = (
            f'Llevas {actual} {_plural(actual, "día", "días")} sin ir '
            '(contando hoy).'
        )

    tarjeta['medidor'] = _medidor(
        mayor,
        0,
        DIAS_SIN_CAGAR_MAXIMO,
        ESCALA_DIAS_SIN,
        '0',
        f'{ESCALA_DIAS_SIN} días'
    )

    return tarjeta


def _tarjeta_color(metrica):

    tarjeta = _tarjeta(
        'color',
        '🎨',
        'Color',
        metrica,
        'Lo normal: marrón; amarillo o verde, por la comida'
    )

    if metrica['estado'] == SIN_DATOS:
        return tarjeta

    tarjeta['valor'] = f'{metrica["porcentaje_normal"]} % marrón'

    alertas = [
        f'{alerta["cantidad"]} de color '
        f'{FAMILIAS_COLOR[alerta["familia"]][0].lower()} '
        f'({SIGNIFICADO_ALERTA[alerta["familia"]]})'
        for alerta in metrica['alertas']
    ]

    if metrica['estado'] == FUERA:
        tarjeta['detalle'] = 'Un color de alerta se repite.'

    elif alertas:
        tarjeta['detalle'] = 'Un color de alerta suelto.'

    elif metrica['estado'] == ATENCION:
        tarjeta['detalle'] = 'Poco marrón: suele venir de la comida.'

    else:
        tarjeta['detalle'] = 'Dentro de lo normal.'

    if alertas:
        tarjeta['nota'] = 'Colores de alerta: ' + ', '.join(alertas) + '.'

    alerta = max(
        100 - metrica['porcentaje_normal'] - metrica['porcentaje_dieta'],
        0
    )

    tarjeta['reparto'] = [
        {
            'clase': 'color-marron',
            'nombre': 'Marrón',
            'porcentaje': metrica['porcentaje_normal'],
        },
        {
            'clase': 'color-dieta',
            'nombre': 'Por la comida',
            'porcentaje': metrica['porcentaje_dieta'],
        },
        {
            'clase': 'color-alerta',
            'nombre': 'De alerta',
            'porcentaje': alerta,
        },
    ]

    return tarjeta


def _tarjeta_horario(metrica):

    tarjeta = _tarjeta(
        'horario',
        '🌅',
        'Horario',
        metrica,
        'Lo más común: por la mañana'
    )

    if metrica['estado'] == SIN_DATOS:
        return tarjeta

    principal = metrica['principal']

    tarjeta['valor'] = principal['nombre']
    tarjeta['detalle'] = (
        f'El {principal["porcentaje"]} % de tus cagadas. '
        'No se califica: cada cuerpo tiene su hora.'
    )

    tarjeta['reparto'] = [
        {
            'clase': f'franja-{franja["clave"]}',
            'nombre': franja['nombre'],
            'porcentaje': franja['porcentaje'],
        }
        for franja in metrica['franjas']
    ]

    return tarjeta


# =========================================================
# TODO LO DE LA SECCIÓN «TÚ»
# =========================================================

def seccion_tu(comparacion):
    """Contexto de la sección «Tú» a partir de comparar_con_referencia()."""

    seccion = {
        'ventana': comparacion['ventana'],
        'opciones': OPCIONES_VENTANA,
        'desde': comparacion['desde'],
        'hoy': comparacion['hoy'],
        'dias': comparacion['dias'],
        'total': comparacion['total'],
        'tarjetas': [],
        'resumen': [],
        'aviso_medico': '',
    }

    metricas = comparacion['metricas']

    if metricas is None:
        return seccion

    seccion['tarjetas'] = [
        _tarjeta_frecuencia(metricas['frecuencia']),
        _tarjeta_duracion(metricas['duracion']),
        _tarjeta_consistencia(metricas['consistencia']),
        _tarjeta_dias_sin(metricas['dias_sin']),
        _tarjeta_color(metricas['color']),
        _tarjeta_horario(metricas['horario']),
    ]

    seccion['resumen'] = [
        {
            'estado': estado,
            'etiqueta': ETIQUETAS_ESTADO[estado],
            'cantidad': comparacion['resumen'][estado],
        }
        for estado in ORDEN_ESTADOS
        if comparacion['resumen'][estado]
    ]

    color = metricas['color']

    if color.get('alerta_repetida'):

        significados = sorted({
            SIGNIFICADO_ALERTA[alerta['familia']]
            for alerta in color['alertas']
        })

        seccion['aviso_medico'] = (
            'Has registrado varias veces un color de alerta ('
            + ' o '.join(significados)
            + '). Si no se explica por algo que comiste o tomaste '
            '(remolacha, hierro, bismuto…), consulta a un médico.'
        )

    return seccion
