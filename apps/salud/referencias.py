"""
Valores de referencia de una persona sana para la página «Salud».

Son orientativos (no es consejo médico). Cada constante dice de dónde sale;
las URL están en FUENTES. Los cálculos de salud.py (paso 3) y los textos de
TARJETAS_NORMALES usan estas mismas constantes, así que cambiar un número
aquí lo cambia en todas partes.
"""

from datetime import timedelta


# ---------------------------------------------------------------------------
# Frecuencia (estudio Popcol, 2010): lo normal está entre 3 a la semana y
# 3 al día. Roma IV cuenta menos de 3 a la semana como criterio de
# estreñimiento.
# ---------------------------------------------------------------------------

FRECUENCIA_MINIMA_SEMANA = 3

FRECUENCIA_MAXIMA_DIA = 3


# ---------------------------------------------------------------------------
# Duración (Cleveland Clinic, Geisinger): los médicos recomiendan no pasar
# de 5 a 10 minutos sentado; más tiempo, sobre todo haciendo fuerza, se
# asocia a hemorroides.
# ---------------------------------------------------------------------------

DURACION_IDEAL = timedelta(minutes=5)

DURACION_MAXIMA_RECOMENDADA = timedelta(minutes=10)


# ---------------------------------------------------------------------------
# Días seguidos sin cagar: más de 3 suele considerarse estreñimiento
# (coincide con el mínimo de 3 a la semana).
# ---------------------------------------------------------------------------

DIAS_SIN_CAGAR_MAXIMO = 3


# ---------------------------------------------------------------------------
# Consistencia (criterios Roma IV): las heces duras (Bristol 1–2) o el
# esfuerzo en más del 25 % de las veces son criterio de estreñimiento;
# las líquidas (Bristol 6–7) en más del 25 %, de diarrea funcional.
# ---------------------------------------------------------------------------

PORCENTAJE_ROMA = 25


# ---------------------------------------------------------------------------
# Color (Mayo Clinic). Claves de FAMILIAS_COLOR (cagadas/colores.py).
# Marrón es lo normal; amarillo, verde y otros tonos suelen venir de la
# comida o de colorantes; rojo y negro pueden ser sangre y muy claro, falta
# de bilis: si se repiten, consultar al médico.
# ---------------------------------------------------------------------------

COLORES_NORMALES = ('marron',)

COLORES_POR_DIETA = ('amarillo', 'verde', 'otro')

COLORES_ALERTA = ('rojo', 'negro', 'claro')


# ---------------------------------------------------------------------------
# Textos de la sección «Lo normal». Se construyen con las constantes de
# arriba para que nunca digan un número distinto al que se usa al comparar.
# ---------------------------------------------------------------------------

def _minutos(duracion):

    return int(duracion.total_seconds() // 60)


TARJETAS_NORMALES = [
    {
        'clave': 'frecuencia',
        'icono': '📅',
        'titulo': 'Frecuencia',
        'valor': (
            f'De {FRECUENCIA_MINIMA_SEMANA} a la semana '
            f'a {FRECUENCIA_MAXIMA_DIA} al día'
        ),
        'texto': (
            'No hace falta ir todos los días. Importa más tener un ritmo '
            'estable que el número exacto.'
        ),
    },
    {
        'clave': 'duracion',
        'icono': '⏱️',
        'titulo': 'Duración',
        'valor': (
            f'Unos {_minutos(DURACION_IDEAL)} min, '
            f'máximo {_minutos(DURACION_MAXIMA_RECOMENDADA)} min'
        ),
        'texto': (
            'Quedarse sentado mucho rato, y más haciendo fuerza, favorece '
            'las hemorroides. Si no sale, mejor levantarse y volver luego.'
        ),
    },
    {
        'clave': 'consistencia',
        'icono': '✅',
        'titulo': 'Consistencia',
        'valor': 'Casi siempre «Normal»',
        'texto': (
            f'Si sale dura en más del {PORCENTAJE_ROMA} % de las veces es '
            f'señal de estreñimiento; líquida en más del {PORCENTAJE_ROMA} %, '
            'de diarrea.'
        ),
    },
    {
        'clave': 'dias_sin',
        'icono': '⏳',
        'titulo': 'Días sin cagar',
        'valor': f'No más de {DIAS_SIN_CAGAR_MAXIMO} seguidos',
        'texto': (
            'Pasar más días sin ir suele indicar estreñimiento. '
            'Ayudan el agua, la fibra y moverse.'
        ),
    },
    {
        'clave': 'color',
        'icono': '🎨',
        'titulo': 'Color',
        'valor': 'Marrón',
        'texto': (
            'Amarillo o verde suelen venir de la comida. Rojo o negro pueden '
            'ser sangre y muy claro, falta de bilis: si se repite, al médico.'
        ),
    },
    {
        'clave': 'horario',
        'icono': '🌅',
        'titulo': 'Horario',
        'valor': 'Lo más común: por la mañana',
        'texto': (
            'Al despertar y después de comer el intestino se activa. '
            'Ir más o menos a la misma hora es buena señal.'
        ),
    },
]


FUENTES = [
    (
        'Frecuencia normal (estudio Popcol, 2010)',
        'https://pubmed.ncbi.nlm.nih.gov/20205503/'
    ),
    (
        'Criterios Roma IV de estreñimiento funcional (MDCalc)',
        'https://www.mdcalc.com/calc/10003/rome-iv-diagnostic-criteria-functional-constipation'
    ),
    (
        'Cómo prevenir las hemorroides (Cleveland Clinic)',
        'https://health.clevelandclinic.org/how-to-prevent-hemorrhoids'
    ),
    (
        'Color de las heces: cuándo preocuparse (Mayo Clinic)',
        'https://www.mayoclinic.org/healthy-lifestyle/consumer-health/expert-answers/stool-color/faq-20058080'
    ),
]