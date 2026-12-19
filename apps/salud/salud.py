"""
Comparación de las cagadas del usuario con las referencias de una persona
sana (referencias.py). Es lo que muestra la sección «Tú» de la página Salud.

Cuenta todas las cagadas del usuario (públicas y privadas), con la fecha y
la hora de Bogotá, en una sola consulta; todo lo demás se hace en Python.

Cada métrica devuelve un `estado`:
    bien       dentro de lo normal
    atencion   dentro, pero cerca del límite (o un caso suelto)
    fuera      fuera de lo normal
    sin_datos  todavía no hay datos suficientes (`faltan` dice cuántos)
    info       solo informativa, no se califica (horario)
"""

from collections import Counter
from datetime import timedelta

from django.utils import timezone

from apps.cagadas.colores import familia_color
from apps.cagadas.models import Cagada

from .referencias import (
    COLORES_ALERTA,
    COLORES_NORMALES,
    COLORES_POR_DIETA,
    DIAS_SIN_CAGAR_MAXIMO,
    DURACION_MAXIMA_RECOMENDADA,
    FRECUENCIA_MAXIMA_DIA,
    FRECUENCIA_MINIMA_SEMANA,
    PORCENTAJE_ROMA,
)


BIEN = 'bien'
ATENCION = 'atencion'
FUERA = 'fuera'
SIN_DATOS = 'sin_datos'
INFO = 'info'


# Ventanas que se pueden elegir con ?ventana= (días; None = todo el historial)
VENTANAS = {
    '30': 30,
    '90': 90,
    'todo': None,
}

VENTANA_POR_DEFECTO = '30'

# Mínimos para calificar una métrica (con menos, estado «sin_datos»)
MINIMO_DIAS = 7

MINIMO_CAGADAS = 5

# Dentro del rango pero a menos de este % del límite → «atencion»
MARGEN_ATENCION = 20

# Consistencia: con menos de este % de «Normal» → «atencion»
NORMAL_MINIMO = 50

# Color: marrón en menos de este % → «atencion»
COLOR_NORMAL_MINIMO = 50

# Color: desde cuántas cagadas de un color de alerta se dice que «se repite»
ALERTAS_REPETIDAS = 2

# Franjas del horario: (clave, nombre, hora de inicio, hora de fin)
FRANJAS = [
    ('madrugada', 'De madrugada', 0, 6),
    ('manana', 'Por la mañana', 6, 12),
    ('tarde', 'Por la tarde', 12, 19),
    ('noche', 'Por la noche', 19, 24),
]


# =========================================================
# UTILIDADES
# =========================================================

def ventana_valida(valor):
    """Clave de VENTANAS; un valor desconocido da la ventana por defecto."""

    if valor in VENTANAS:
        return valor

    return VENTANA_POR_DEFECTO


def _porcentaje(parte, total):
    """Porcentaje entero (0-100); 0 si no hay total."""

    if not total:
        return 0

    return round(parte / total * 100)


def _sin_datos(faltan, unidad):
    """Métrica que aún no se puede calificar."""

    return {
        'estado': SIN_DATOS,
        'faltan': faltan,
        'unidad': unidad,
    }


def _faltan_cagadas(cantidad):

    if cantidad < MINIMO_CAGADAS:
        return _sin_datos(
            MINIMO_CAGADAS - cantidad,
            'cagadas'
        )

    return None


def registros_de(cagadas):
    """
    Una consulta: fecha y hora locales (Bogotá), duración en segundos,
    consistencia y color de cada cagada, de la más antigua a la más reciente.
    """

    registros = []

    for fila in cagadas.order_by('hora_inicio_cagada').values(
        'hora_inicio_cagada',
        'duracion',
        'consistencia',
        'color',
    ):
        local = timezone.localtime(fila['hora_inicio_cagada'])

        registros.append({
            'fecha': local.date(),
            'hora': local.hour,
            'segundos': (
                fila['duracion'].total_seconds()
                if fila['duracion'] is not None
                else None
            ),
            'consistencia': fila['consistencia'],
            'color': fila['color'],
        })

    return registros


# =========================================================
# MÉTRICAS
# =========================================================

def _frecuencia(cantidad, dias):
    """Cagadas por semana y por día frente a «de 3 a la semana a 3 al día»."""

    if dias < MINIMO_DIAS:
        return _sin_datos(
            MINIMO_DIAS - dias,
            'días'
        )

    por_dia = cantidad / dias
    por_semana = por_dia * 7

    margen = MARGEN_ATENCION / 100

    if (
        por_semana < FRECUENCIA_MINIMA_SEMANA
        or por_dia > FRECUENCIA_MAXIMA_DIA
    ):
        estado = FUERA

    elif (
        por_semana < FRECUENCIA_MINIMA_SEMANA * (1 + margen)
        or por_dia > FRECUENCIA_MAXIMA_DIA * (1 - margen)
    ):
        estado = ATENCION

    else:
        estado = BIEN

    return {
        'estado': estado,
        'por_dia': round(por_dia, 1),
        'por_semana': round(por_semana, 1),
        'pocas': por_semana < FRECUENCIA_MINIMA_SEMANA,
        'muchas': por_dia > FRECUENCIA_MAXIMA_DIA,
    }


def _duracion(registros):
    """Duración media y % de cagadas que pasan del máximo recomendado."""

    segundos = [
        registro['segundos']
        for registro in registros
        if registro['segundos'] is not None
    ]

    falta = _faltan_cagadas(len(segundos))

    if falta:
        return falta

    maximo = DURACION_MAXIMA_RECOMENDADA.total_seconds()

    promedio = sum(segundos) / len(segundos)

    largas = sum(
        1
        for valor in segundos
        if valor > maximo
    )

    porcentaje_largas = _porcentaje(largas, len(segundos))

    if promedio > maximo:
        estado = FUERA

    elif porcentaje_largas > PORCENTAJE_ROMA:
        estado = ATENCION

    else:
        estado = BIEN

    return {
        'estado': estado,
        'promedio': timedelta(seconds=round(promedio)),
        'largas': largas,
        'porcentaje_largas': porcentaje_largas,
    }


def _consistencia(registros):
    """
    Reparto de «¿Cómo salió?» (solo las cagadas que lo tienen) frente a
    Roma IV: dura o líquida en más del PORCENTAJE_ROMA % → fuera.
    """

    valores = [
        registro['consistencia']
        for registro in registros
        if registro['consistencia'] is not None
    ]

    falta = _faltan_cagadas(len(valores))

    if falta:
        falta['con_dato'] = len(valores)
        falta['total'] = len(registros)
        return falta

    conteo = Counter(valores)

    reparto = [
        {
            'valor': valor,
            'nombre': nombre,
            'cantidad': conteo[valor],
            'porcentaje': _porcentaje(conteo[valor], len(valores)),
        }
        for valor, nombre in Cagada.CONSISTENCIAS
    ]

    porcentajes = {
        item['valor']: item['porcentaje']
        for item in reparto
    }

    estrenimiento = porcentajes[Cagada.DURA] > PORCENTAJE_ROMA
    diarrea = porcentajes[Cagada.LIQUIDA] > PORCENTAJE_ROMA

    if estrenimiento or diarrea:
        estado = FUERA

    elif porcentajes[Cagada.NORMAL] < NORMAL_MINIMO:
        estado = ATENCION

    else:
        estado = BIEN

    return {
        'estado': estado,
        'reparto': reparto,
        'porcentaje_normal': porcentajes[Cagada.NORMAL],
        'estrenimiento': estrenimiento,
        'diarrea': diarrea,
        'con_dato': len(valores),
        'total': len(registros),
    }


def _dias_sin(fechas, desde, hoy, dias):
    """
    El hueco más largo (días enteros sin ninguna cagada) que termina dentro
    de la ventana, y los días que lleva ahora sin ir.

    `fechas` son todas las fechas distintas del usuario, ordenadas: un hueco
    que empezó antes de la ventana también cuenta si termina dentro.
    """

    if dias < MINIMO_DIAS:
        return _sin_datos(
            MINIMO_DIAS - dias,
            'días'
        )

    hueco_mayor = 0

    for anterior, siguiente in zip(fechas, fechas[1:]):

        if siguiente < desde:
            continue

        hueco_mayor = max(
            hueco_mayor,
            (siguiente - anterior).days - 1
        )

    # Hoy cuenta como día sin ir mientras no haya ninguna
    actual = (hoy - fechas[-1]).days

    hueco_mayor = max(hueco_mayor, actual)

    if hueco_mayor > DIAS_SIN_CAGAR_MAXIMO:
        estado = FUERA

    elif hueco_mayor == DIAS_SIN_CAGAR_MAXIMO:
        estado = ATENCION

    else:
        estado = BIEN

    return {
        'estado': estado,
        'mayor': hueco_mayor,
        'actual': actual,
    }


def _color(registros):
    """Familias de color: marrón, por la comida y de alerta (rojo, negro, claro)."""

    falta = _faltan_cagadas(len(registros))

    if falta:
        return falta

    familias = Counter(
        familia_color(registro['color'])
        for registro in registros
    )

    total = len(registros)

    normales = sum(familias[clave] for clave in COLORES_NORMALES)
    por_dieta = sum(familias[clave] for clave in COLORES_POR_DIETA)

    alertas = [
        {
            'familia': clave,
            'cantidad': familias[clave],
        }
        for clave in COLORES_ALERTA
        if familias[clave]
    ]

    repetidas = any(
        alerta['cantidad'] >= ALERTAS_REPETIDAS
        for alerta in alertas
    )

    porcentaje_normal = _porcentaje(normales, total)

    if repetidas:
        estado = FUERA

    elif alertas or porcentaje_normal < COLOR_NORMAL_MINIMO:
        estado = ATENCION

    else:
        estado = BIEN

    return {
        'estado': estado,
        'porcentaje_normal': porcentaje_normal,
        'porcentaje_dieta': _porcentaje(por_dieta, total),
        'alertas': alertas,
        'alerta_repetida': repetidas,
    }


def _horario(registros):
    """Reparto por franjas del día (informativo: no se califica)."""

    falta = _faltan_cagadas(len(registros))

    if falta:
        return falta

    total = len(registros)

    franjas = []

    for clave, nombre, inicio, fin in FRANJAS:

        cantidad = sum(
            1
            for registro in registros
            if inicio <= registro['hora'] < fin
        )

        franjas.append({
            'clave': clave,
            'nombre': nombre,
            'cantidad': cantidad,
            'porcentaje': _porcentaje(cantidad, total),
        })

    # Empate → la franja más temprana (orden de FRANJAS)
    principal = max(
        franjas,
        key=lambda franja: franja['cantidad']
    )

    return {
        'estado': INFO,
        'franjas': franjas,
        'principal': principal,
    }


# =========================================================
# COMPARACIÓN COMPLETA
# =========================================================

def comparar_con_referencia(cagadas, ventana=VENTANA_POR_DEFECTO, hoy=None):
    """
    Todo lo que necesita la sección «Tú». Una consulta.

    La ventana empieza `VENTANAS[ventana]` días antes de hoy (incluido hoy),
    o en la primera cagada si el historial es más corto o si es «todo».
    """

    if hoy is None:
        hoy = timezone.localdate()

    ventana = ventana_valida(ventana)

    todos = registros_de(cagadas)

    resultado = {
        'ventana': ventana,
        'hoy': hoy,
    }

    if not todos:
        resultado.update({
            'desde': None,
            'dias': 0,
            'total': 0,
            'metricas': None,
            'resumen': Counter(),
        })
        return resultado

    primera = todos[0]['fecha']

    largo = VENTANAS[ventana]

    if largo is None:
        desde = primera
    else:
        desde = max(
            primera,
            hoy - timedelta(days=largo - 1)
        )

    dias = (hoy - desde).days + 1

    registros = [
        registro
        for registro in todos
        if desde <= registro['fecha'] <= hoy
    ]

    fechas = sorted({
        registro['fecha']
        for registro in todos
        if registro['fecha'] <= hoy
    })

    metricas = {
        'frecuencia': _frecuencia(len(registros), dias),
        'duracion': _duracion(registros),
        'consistencia': _consistencia(registros),
        'dias_sin': _dias_sin(fechas, desde, hoy, dias),
        'color': _color(registros),
        'horario': _horario(registros),
    }

    resultado.update({
        'desde': desde,
        'dias': dias,
        'total': len(registros),
        'metricas': metricas,
        'resumen': Counter(
            metrica['estado']
            for metrica in metricas.values()
        ),
    })

    return resultado