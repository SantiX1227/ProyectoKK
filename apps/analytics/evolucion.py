"""
Evolución en el tiempo (sección #evolucion de la analítica).

Agrupa las cagadas del usuario (públicas y privadas) en las últimas 12
semanas o en los últimos 12 meses, según la hora local de Bogotá, y prepara
las gráficas de línea de la duración y de la calificación promedio y el
reparto de categorías de cada periodo (barras apiladas al 100 %).
"""

from datetime import datetime, time, timedelta

from django.db.models import Avg, Count
from django.db.models.functions import TruncMonth, TruncWeek
from django.utils import timezone

from apps.cagadas.anual import MARGEN_INFERIOR, MARGEN_SUPERIOR
from apps.cagadas.models import Cagada


# valor de ?evolucion= → texto del selector
PERIODOS_EVOLUCION = {
    'semanas': 'Semanas',
    'meses': 'Meses',
}

PERIODO_EVOLUCION_POR_DEFECTO = 'semanas'

CANTIDAD_PERIODOS = 12

# La escala de la calificación es fija (0-5) para que la línea no exagere
NOTA_MAXIMA = 5

# Categorías con color propio en las barras; el resto va junto en «Otras»
CATEGORIAS_DESTACADAS = 4

# Por debajo de este %, el segmento es muy estrecho para escribir el número
PORCENTAJE_MINIMO_TEXTO = 15


def _inicios(periodo, hoy):
    """
    Primer día de cada uno de los últimos CANTIDAD_PERIODOS periodos, del más
    antiguo al actual. Las semanas empiezan el lunes; los meses, el día 1.
    """

    if periodo == 'semanas':

        lunes = hoy - timedelta(days=hoy.weekday())

        return [
            lunes - timedelta(weeks=atras)
            for atras in range(CANTIDAD_PERIODOS - 1, -1, -1)
        ]

    inicios = []

    anio, mes = hoy.year, hoy.month

    for _ in range(CANTIDAD_PERIODOS):

        inicios.append(hoy.replace(year=anio, month=mes, day=1))

        mes -= 1

        if mes == 0:
            anio, mes = anio - 1, 12

    return list(reversed(inicios))


def _altura(valor, maximo):
    """Posición vertical (0 = arriba, 100 = abajo), con los márgenes de «Tu año»."""

    alto_util = 100 - MARGEN_SUPERIOR - MARGEN_INFERIOR

    proporcion = valor / maximo if maximo else 0

    return round(
        100 - MARGEN_INFERIOR - proporcion * alto_util,
        1
    )


def grafica_linea(periodos, clave, maximo, promedio, a_numero):
    """
    Datos de una gráfica de línea (viewBox 0 0 100 100) para la plantilla:

    - puntos: uno por periodo, con 'inicio', 'es_actual', 'valor' e 'y'
      ('y' y 'valor' son None si ese periodo no tiene cagadas: no hay punto).
    - tramos: la línea se corta donde faltan datos; cada tramo trae su
      'linea' (polyline) y su 'area' (polygon).
    - promedio e y_promedio: la línea discontinua.

    `a_numero` convierte el valor en un número (p. ej. timedelta → segundos).
    """

    total = len(periodos)

    puntos = []
    tramos = []
    tramo = []

    for posicion, fila in enumerate(periodos):

        valor = fila[clave]

        x = round(
            (posicion + 0.5) * 100 / total,
            2
        )

        y = None if valor is None else _altura(a_numero(valor), maximo)

        puntos.append({
            'inicio': fila['inicio'],
            'es_actual': fila['es_actual'],
            'valor': valor,
            'y': y,
        })

        if y is None:
            if tramo:
                tramos.append(tramo)
            tramo = []
        else:
            tramo.append((x, y))

    if tramo:
        tramos.append(tramo)

    return {
        'puntos': puntos,
        'tramos': [
            {
                'linea': ' '.join(f'{x},{y}' for x, y in tramo),
                'area': (
                    f'{tramo[0][0]},100 '
                    + ' '.join(f'{x},{y}' for x, y in tramo)
                    + f' {tramo[-1][0]},100'
                ),
            }
            for tramo in tramos
        ],
        'promedio': promedio,
        'y_promedio': (
            None
            if promedio is None
            else _altura(a_numero(promedio), maximo)
        ),
    }


def reparto_categorias(cagadas, periodos, desde, truncar):
    """
    Reparto de categorías de cada periodo (una consulta).

    Las CATEGORIAS_DESTACADAS más usadas en toda la ventana tienen color propio
    (índices 1-4; en un empate, la de menor número) y las demás van juntas en
    «Otras» (índice 5). Devuelve la leyenda y, por periodo, sus segmentos
    (porcentaje sobre el total de ese periodo, que suman 100).
    """

    nombres = dict(Cagada.CATEGORIAS)

    filas = (
        cagadas
        .filter(hora_inicio_cagada__gte=desde)
        .annotate(inicio=truncar('hora_inicio_cagada'))
        .values('inicio', 'categorizacion')
        .annotate(cantidad=Count('id'))
    )

    # {inicio: {categoría: cantidad}} y totales de la ventana por categoría
    por_periodo = {}
    totales = {}

    for fila in filas:

        inicio = timezone.localtime(fila['inicio']).date()
        categoria = fila['categorizacion']

        por_periodo.setdefault(inicio, {})[categoria] = fila['cantidad']
        totales[categoria] = totales.get(categoria, 0) + fila['cantidad']

    destacadas = sorted(
        totales,
        key=lambda categoria: (-totales[categoria], categoria)
    )[:CATEGORIAS_DESTACADAS]

    hay_otras = len(totales) > len(destacadas)

    leyenda = [
        {
            'indice': indice,
            'nombre': nombres.get(categoria, 'Categoría desconocida'),
        }
        for indice, categoria in enumerate(destacadas, start=1)
    ]

    if hay_otras:
        leyenda.append({
            'indice': CATEGORIAS_DESTACADAS + 1,
            'nombre': 'Otras',
        })

    barras = []

    for periodo in periodos:

        conteos = por_periodo.get(periodo['inicio'], {})
        total = sum(conteos.values())

        grupos = [
            (
                indice,
                nombres.get(categoria, 'Categoría desconocida'),
                conteos.get(categoria, 0),
            )
            for indice, categoria in enumerate(destacadas, start=1)
        ]

        if hay_otras:
            grupos.append((
                CATEGORIAS_DESTACADAS + 1,
                'Otras',
                sum(
                    cantidad
                    for categoria, cantidad in conteos.items()
                    if categoria not in destacadas
                ),
            ))

        segmentos = []

        for indice, nombre, cantidad in grupos:

            if not cantidad:
                continue

            porcentaje = cantidad * 100 / total

            segmentos.append({
                'indice': indice,
                'nombre': nombre,
                'cantidad': cantidad,
                'porcentaje': porcentaje,
                'mostrar_texto': porcentaje >= PORCENTAJE_MINIMO_TEXTO,
            })

        barras.append({
            'inicio': periodo['inicio'],
            'es_actual': periodo['es_actual'],
            'total': total,
            'segmentos': segmentos,
        })

    return {
        'leyenda': leyenda,
        'barras': barras,
    }


def _segundos(valor):

    return valor.total_seconds()


def evolucion(cagadas, periodo=None, hoy=None):
    """
    Evolución de las últimas 12 semanas o 12 meses (una consulta).

    Un periodo desconocido vuelve a PERIODO_EVOLUCION_POR_DEFECTO.
    Los promedios de la leyenda son de todas las cagadas de la ventana
    (no la media de los periodos). Dos consultas: una para las líneas y
    otra para el reparto de categorías.
    """

    if periodo not in PERIODOS_EVOLUCION:
        periodo = PERIODO_EVOLUCION_POR_DEFECTO

    if hoy is None:
        hoy = timezone.localdate()

    inicios = _inicios(periodo, hoy)

    desde = timezone.make_aware(
        datetime.combine(inicios[0], time.min)
    )

    truncar = TruncWeek if periodo == 'semanas' else TruncMonth

    filas = (
        cagadas
        .filter(hora_inicio_cagada__gte=desde)
        .annotate(inicio=truncar('hora_inicio_cagada'))
        .values('inicio')
        .annotate(
            cantidad=Count('id'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
    )

    por_inicio = {
        timezone.localtime(fila['inicio']).date(): fila
        for fila in filas
    }

    periodos = []

    for inicio in inicios:

        fila = por_inicio.get(inicio, {})

        periodos.append({
            'inicio': inicio,
            'es_actual': inicio == inicios[-1],
            'cantidad': fila.get('cantidad', 0),
            'duracion_promedio': fila.get('duracion_promedio'),
            'calificacion_promedio': fila.get('calificacion_promedio'),
        })

    # Promedios ponderados por cantidad: los de todas las cagadas de la ventana
    con_datos = [
        fila
        for fila in periodos
        if fila['cantidad'] and fila['duracion_promedio'] is not None
    ]

    total = sum(fila['cantidad'] for fila in periodos)

    if con_datos:

        cantidad_con_datos = sum(fila['cantidad'] for fila in con_datos)

        duracion_promedio = sum(
            (fila['duracion_promedio'] * fila['cantidad'] for fila in con_datos),
            timedelta()
        ) / cantidad_con_datos

        calificacion_promedio = sum(
            float(fila['calificacion_promedio']) * fila['cantidad']
            for fila in con_datos
        ) / cantidad_con_datos

        duracion_maxima = max(
            fila['duracion_promedio'].total_seconds()
            for fila in con_datos
        )

    else:

        duracion_promedio = None
        calificacion_promedio = None
        duracion_maxima = 0

    return {
        'periodo': periodo,
        'opciones': list(PERIODOS_EVOLUCION.items()),
        'periodos': periodos,
        'total': total,
        'duracion': grafica_linea(
            periodos,
            'duracion_promedio',
            duracion_maxima,
            duracion_promedio,
            _segundos
        ),
        'calificacion': grafica_linea(
            periodos,
            'calificacion_promedio',
            NOTA_MAXIMA,
            calificacion_promedio,
            float
        ),
        'categorias': reparto_categorias(
            cagadas,
            periodos,
            desde,
            truncar
        ),
    }
