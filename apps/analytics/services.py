"""
Cálculos de la analítica (apps/analytics).

Las vistas de views.py solo cargan los datos, llaman a estas funciones
y renderizan; aquí no se usa `request`.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import (
    Avg,
    Count,
    Max,
    Min,
    Sum
)
from django.db.models.functions import (
    ExtractHour,
    ExtractWeekDay,
    TruncMonth
)

from apps.cagadas.models import Cagada
from apps.cagadas.rachas import racha_mas_larga
from apps.ubicaciones.geografia import mayor_distancia


Usuario = get_user_model()


# Nombres de ExtractWeekDay (1 = domingo … 7 = sábado), en el orden de las gráficas
NOMBRES_DIAS = {
    1: 'Domingo',
    2: 'Lunes',
    3: 'Martes',
    4: 'Miércoles',
    5: 'Jueves',
    6: 'Viernes',
    7: 'Sábado',
}


def usuarios_comparables(usuario):
    """
    Usuarios activos con los que se puede comparar `usuario`: todos menos él
    y los superusuarios, que solo administran la app.
    """

    return (
        Usuario.objects
        .filter(
            is_active=True,
            is_superuser=False
        )
        .exclude(id=usuario.id)
        .order_by('username')
    )
# =========================================================
# AGRUPACIONES Y EXTREMOS (reutilizables)
# =========================================================

def agrupar_por_dia(cagadas, **agregados):
    """
    Una consulta: {día de ExtractWeekDay (1-7): fila con los agregados}.
    Los días sin cagadas no aparecen.
    """

    filas = (
        cagadas
        .annotate(dia=ExtractWeekDay('hora_inicio_cagada'))
        .values('dia')
        .annotate(**agregados)
        .order_by('dia')
    )

    return {
        fila['dia']: fila
        for fila in filas
    }


def agrupar_por_hora(cagadas, **agregados):
    """
    Una consulta: {hora local (0-23): fila con los agregados}.
    Las horas sin cagadas no aparecen.
    """

    filas = (
        cagadas
        .annotate(hora=ExtractHour('hora_inicio_cagada'))
        .values('hora')
        .annotate(**agregados)
        .order_by('hora')
    )

    return {
        fila['hora']: fila
        for fila in filas
    }


def porcentaje(parte, total):
    """Porcentaje (0-100) de `parte` sobre `total`; 0 si no hay total."""

    if not total:
        return 0

    return parte / total * 100


def extremo(filas, clave, mayor=True):
    """
    Fila con el valor más alto (o más bajo) de `clave`, ignorando los None.
    En un empate gana la primera de la lista (la lista ya viene ordenada).
    None si no hay ninguna.
    """

    candidatas = [
        fila
        for fila in filas
        if fila[clave] is not None
    ]

    if not candidatas:
        return None

    elegir = max if mayor else min

    return elegir(
        candidatas,
        key=lambda fila: fila[clave]
    )


def _nombre_y_valor(fila, clave):
    """(nombre, valor) de una fila de extremo, o (None, None) si no hay."""

    if fila is None:
        return None, None

    return fila['nombre'], fila[clave]


# =========================================================
# ANALÍTICA PERSONAL (todas las cagadas del usuario)
# =========================================================

def resumen_personal(cagadas):
    """Fase A: totales, duraciones, nota media y primera/última cagada."""

    return cagadas.aggregate(
        total_cagadas=Count('id'),
        duracion_total=Sum('duracion'),
        duracion_promedio=Avg('duracion'),
        cagada_mas_larga=Max('duracion'),
        cagada_mas_corta=Min('duracion'),
        calificacion_promedio=Avg('calificacion'),
        primera_cagada=Min('hora_inicio_cagada'),
        ultima_cagada=Max('hora_inicio_cagada'),
    )


def analitica_temporal(cagadas):
    """
    Fase B: por día de la semana, por hora y por mes (hora local de Bogotá),
    con los máximos para escalar las gráficas. Tres consultas.
    """

    por_dia = agrupar_por_dia(
        cagadas,
        cantidad=Count('id'),
        duracion_promedio=Avg('duracion'),
        calificacion_promedio=Avg('calificacion'),
    )

    por_hora = agrupar_por_hora(
        cagadas,
        cantidad=Count('id'),
        duracion_promedio=Avg('duracion'),
    )

    cagadas_por_mes = list(
        cagadas
        .annotate(mes=TruncMonth('hora_inicio_cagada'))
        .values('mes')
        .annotate(cantidad=Count('id'))
        .order_by('mes')
    )

    # Todos los días (Domingo…Sábado) y todas las horas, también los vacíos
    cagadas_por_dia = {}
    duracion_promedio_por_dia = {}
    calificacion_promedio_por_dia = {}

    for dia_id, nombre in NOMBRES_DIAS.items():

        fila = por_dia.get(dia_id, {})

        cagadas_por_dia[nombre] = fila.get('cantidad', 0)
        duracion_promedio_por_dia[nombre] = fila.get('duracion_promedio')
        calificacion_promedio_por_dia[nombre] = fila.get('calificacion_promedio')

    cagadas_por_hora = {}
    duracion_promedio_por_hora = {}

    for hora in range(24):

        fila = por_hora.get(hora, {})

        cagadas_por_hora[hora] = fila.get('cantidad', 0)
        duracion_promedio_por_hora[hora] = fila.get('duracion_promedio')

    return {
        'cagadas_por_dia': cagadas_por_dia,
        'cagadas_por_hora': cagadas_por_hora,
        'cagadas_por_mes': cagadas_por_mes,
        'maximo_por_dia': max(cagadas_por_dia.values()),
        'maximo_por_hora': max(cagadas_por_hora.values()),
        'maximo_por_mes': max(
            (fila['cantidad'] for fila in cagadas_por_mes),
            default=0
        ),
        'duracion_promedio_por_dia': duracion_promedio_por_dia,
        'calificacion_promedio_por_dia': calificacion_promedio_por_dia,
        'duracion_promedio_por_hora': duracion_promedio_por_hora,
    }


def analitica_categorias(cagadas, total):
    """
    Fase C: estadísticas por categoría, sus extremos y la distribución
    de notas. Dos consultas; los extremos salen de la misma lista.
    """

    nombres_categorias = dict(Cagada.CATEGORIAS)

    estadisticas = (
        cagadas
        .values('categorizacion')
        .annotate(
            cantidad=Count('id'),
            duracion_total=Sum('duracion'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
        .order_by('categorizacion')
    )

    categorias = [
        {
            'id': fila['categorizacion'],
            'nombre': nombres_categorias.get(
                fila['categorizacion'],
                'Categoría desconocida'
            ),
            'cantidad': fila['cantidad'],
            'porcentaje': porcentaje(fila['cantidad'], total),
            'duracion_total': fila['duracion_total'],
            'duracion_promedio': fila['duracion_promedio'],
            'calificacion_promedio': fila['calificacion_promedio'],
        }
        for fila in estadisticas
    ]

    mayor_duracion = _nombre_y_valor(
        extremo(categorias, 'duracion_promedio'),
        'duracion_promedio'
    )
    mas_frecuente = _nombre_y_valor(
        extremo(categorias, 'cantidad'),
        'cantidad'
    )
    mejor_calificada = _nombre_y_valor(
        extremo(categorias, 'calificacion_promedio'),
        'calificacion_promedio'
    )
    peor_calificada = _nombre_y_valor(
        extremo(categorias, 'calificacion_promedio', mayor=False),
        'calificacion_promedio'
    )

    # Cuántas veces salió cada nota dentro de cada categoría
    distribucion = {}

    filas_distribucion = (
        cagadas
        .values('categorizacion', 'calificacion')
        .annotate(cantidad=Count('id'))
        .order_by('categorizacion', 'calificacion')
    )

    for fila in filas_distribucion:

        distribucion.setdefault(
            fila['categorizacion'],
            []
        ).append({
            'calificacion': fila['calificacion'],
            'cantidad': fila['cantidad'],
        })

    return {
        'analitica_categorias': categorias,
        'categoria_mayor_duracion_nombre': mayor_duracion[0],
        'categoria_mayor_duracion_valor': mayor_duracion[1],
        'categoria_mas_frecuente_nombre': mas_frecuente[0],
        'categoria_mas_frecuente_cantidad': mas_frecuente[1],
        'categoria_mejor_calificada_nombre': mejor_calificada[0],
        'categoria_mejor_calificada_valor': mejor_calificada[1],
        'categoria_peor_calificada_nombre': peor_calificada[0],
        'categoria_peor_calificada_valor': peor_calificada[1],
        'distribucion_por_categoria': distribucion,
    }


def analitica_espacial(cagadas, total):
    """
    Fase D: estadísticas por lugar (con coordenadas: solo para la analítica
    privada) y sus extremos. Una consulta; la lista va de más a menos usado
    y, en un empate, gana el lugar que aparece antes.
    """

    estadisticas = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre',
            'ubicacion__latitud',
            'ubicacion__longitud'
        )
        .annotate(
            cantidad=Count('id'),
            duracion_total=Sum('duracion'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
        .order_by('-cantidad', 'ubicacion__nombre', 'ubicacion')
    )

    ubicaciones = [
        {
            'id': fila['ubicacion'],
            'nombre': fila['ubicacion__nombre'],
            'cantidad': fila['cantidad'],
            'porcentaje': porcentaje(fila['cantidad'], total),
            'duracion_total': fila['duracion_total'],
            'duracion_promedio': fila['duracion_promedio'],
            'calificacion_promedio': fila['calificacion_promedio'],
            'latitud': fila['ubicacion__latitud'],
            'longitud': fila['ubicacion__longitud'],
        }
        for fila in estadisticas
    ]

    mas_utilizada = _nombre_y_valor(
        extremo(ubicaciones, 'cantidad'),
        'cantidad'
    )
    mayor_duracion = _nombre_y_valor(
        extremo(ubicaciones, 'duracion_promedio'),
        'duracion_promedio'
    )
    menor_duracion = _nombre_y_valor(
        extremo(ubicaciones, 'duracion_promedio', mayor=False),
        'duracion_promedio'
    )
    mejor_calificada = _nombre_y_valor(
        extremo(ubicaciones, 'calificacion_promedio'),
        'calificacion_promedio'
    )
    peor_calificada = _nombre_y_valor(
        extremo(ubicaciones, 'calificacion_promedio', mayor=False),
        'calificacion_promedio'
    )
    mayor_tiempo = _nombre_y_valor(
        extremo(ubicaciones, 'duracion_total'),
        'duracion_total'
    )

    return {
        'analitica_ubicaciones': ubicaciones,
        'ubicacion_mas_utilizada_nombre': mas_utilizada[0],
        'ubicacion_mas_utilizada_cantidad': mas_utilizada[1],
        'ubicacion_mayor_duracion_nombre': mayor_duracion[0],
        'ubicacion_mayor_duracion_valor': mayor_duracion[1],
        'ubicacion_menor_duracion_nombre': menor_duracion[0],
        'ubicacion_menor_duracion_valor': menor_duracion[1],
        'ubicacion_mejor_calificada_nombre': mejor_calificada[0],
        'ubicacion_mejor_calificada_valor': mejor_calificada[1],
        'ubicacion_peor_calificada_nombre': peor_calificada[0],
        'ubicacion_peor_calificada_valor': peor_calificada[1],
        'ubicacion_mayor_tiempo_nombre': mayor_tiempo[0],
        'ubicacion_mayor_tiempo_valor': mayor_tiempo[1],
    }


# =========================================================
# UTILIDADES DE LA COMPARACIÓN
# =========================================================

def a_numero(valor):
    """
    Convierte timedelta, Decimal o int en un número comparable.
    None se mantiene como None (sin datos).
    """

    if valor is None:
        return None

    if isinstance(valor, timedelta):
        return valor.total_seconds()

    return float(valor)


def ganador(valor_actual, valor_comparado, mayor_gana=True):
    """
    Devuelve 'actual', 'comparado', 'empate' o None (ninguno tiene datos).
    Si solo uno tiene datos, gana ese.
    """

    actual = a_numero(valor_actual)
    comparado = a_numero(valor_comparado)

    if actual is None and comparado is None:
        return None

    if comparado is None:
        return 'actual'

    if actual is None:
        return 'comparado'

    if actual == comparado:
        return 'empate'

    if (actual > comparado) == mayor_gana:
        return 'actual'

    return 'comparado'


def ganador_parejo(valor_actual, valor_comparado, mayor_gana=True):
    """
    Como ganador, pero solo hay ganador si ambos tienen datos
    (para días, horas o categorías donde uno no participó).
    """

    if valor_actual is None or valor_comparado is None:
        return None

    return ganador(
        valor_actual,
        valor_comparado,
        mayor_gana
    )


def reparto(valor_actual, valor_comparado):
    """
    Porcentaje (0-100) de la barra de duelo que corresponde
    al usuario actual. 50 si ninguno tiene datos.
    """

    actual = a_numero(valor_actual) or 0
    comparado = a_numero(valor_comparado) or 0

    total = actual + comparado

    if not total:
        return 50

    return round(
        actual / total * 100
    )


def metrica(
    icono,
    nombre,
    tipo,
    valor_actual,
    valor_comparado,
    criterio,
    mayor_gana=True,
    puntua=True
):
    """
    Una fila del duelo: valores de ambos, quién gana y el reparto de la barra.
    tipo: 'numero', 'duracion', 'nota', 'distancia' o 'dias'
    (cómo se muestra en la plantilla).
    """

    if puntua:
        quien_gana = ganador(
            valor_actual,
            valor_comparado,
            mayor_gana
        )
    else:
        quien_gana = None

    return {
        'icono': icono,
        'nombre': nombre,
        'tipo': tipo,
        'actual': valor_actual,
        'comparado': valor_comparado,
        'criterio': criterio,
        'puntua': puntua,
        'ganador': quien_gana,
        'reparto': reparto(
            valor_actual,
            valor_comparado
        ),
    }


def favorito(elementos, lado):
    """
    Elemento (día, hora o categoría) con más cagadas para un lado
    ('actual' o 'comparado'). None si ese lado no tiene ninguna.
    """

    mejor = max(
        elementos,
        key=lambda elemento: elemento[lado]['cantidad'],
        default=None
    )

    if mejor is None or not mejor[lado]['cantidad']:
        return None

    return mejor


def perfil(comparacion_dias, comparacion_horas, comparacion_categorias, lado):
    """
    Día favorito, hora pico y categoría favorita de un lado.
    """

    dia = favorito(comparacion_dias, lado)
    hora = favorito(comparacion_horas, lado)
    categoria = favorito(comparacion_categorias, lado)

    return {
        'dia': dia['nombre'] if dia else None,
        'hora': f"{hora['hora']:02d}:00" if hora else None,
        'categoria': categoria['nombre'] if categoria else None,
    }


def trotamundos(cagadas):
    """
    Mayor distancia en metros entre dos de los lugares donde ha cagado
    (solo lugares con coordenadas). None si tiene menos de dos.
    En la comparación solo se muestra la distancia: nunca las
    coordenadas ni los nombres de los lugares del otro usuario.
    """

    puntos = (
        cagadas
        .filter(
            ubicacion__latitud__isnull=False,
            ubicacion__longitud__isnull=False
        )
        .values_list(
            'ubicacion__latitud',
            'ubicacion__longitud'
        )
        .distinct()
    )

    return mayor_distancia(
        puntos
    )


def fidelidad(cagadas):
    """
    "Fiel a su trono": porcentaje (0-100) de sus cagadas con ubicación
    que hizo en su lugar más usado. None si ninguna tiene ubicación.
    """

    con_lugar = cagadas.filter(
        ubicacion__isnull=False
    )

    total = con_lugar.count()

    if not total:
        return None

    lugar_favorito = (
        con_lugar
        .values('ubicacion')
        .annotate(cantidad=Count('id'))
        .order_by('-cantidad')
        .first()
    )

    return round(
        lugar_favorito['cantidad'] * 100 / total
    )


# =========================================================
# COMPARACIÓN ENTRE USUARIOS (solo cagadas públicas de ambos)
# =========================================================

def resumen_publico(cagadas):
    """Totales del duelo de un usuario."""

    return cagadas.aggregate(
        total_cagadas=Count('id'),
        duracion_total=Sum('duracion'),
        duracion_promedio=Avg('duracion'),
        duracion_maxima=Max('duracion'),
        calificacion_promedio=Avg('calificacion'),
    )


def ubicaciones_usadas(cagadas):
    """
    Cuántos lugares distintos usó. Del otro usuario solo se envía este
    número: nunca nombres ni coordenadas.
    """

    return (
        cagadas
        .filter(ubicacion__isnull=False)
        .values('ubicacion')
        .distinct()
        .count()
    )


def _por_categoria(cagadas):
    """Una consulta: {categoría: fila con cantidad, duración y nota medias}."""

    filas = (
        cagadas
        .values('categorizacion')
        .annotate(
            cantidad=Count('id'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
    )

    return {
        fila['categorizacion']: fila
        for fila in filas
    }


def comparacion_categorias(cagadas_actual, cagadas_comparado, total_actual, total_comparado):
    """Las 10 categorías, cada una con los datos de ambos usuarios."""

    actual = _por_categoria(cagadas_actual)
    comparado = _por_categoria(cagadas_comparado)

    def lado(fila, total):

        cantidad = fila.get('cantidad', 0)

        return {
            'cantidad': cantidad,
            'porcentaje': porcentaje(cantidad, total),
            'duracion_promedio': fila.get('duracion_promedio'),
            'calificacion_promedio': fila.get('calificacion_promedio'),
        }

    return [
        {
            'id': categoria_id,
            'nombre': nombre,
            'actual': lado(actual.get(categoria_id, {}), total_actual),
            'comparado': lado(comparado.get(categoria_id, {}), total_comparado),
        }
        for categoria_id, nombre in Cagada.CATEGORIAS
    ]


def comparacion_dias(cagadas_actual, cagadas_comparado):
    """Los 7 días (Domingo…Sábado), cada uno con los datos de ambos usuarios."""

    agregados = {
        'cantidad': Count('id'),
        'duracion_promedio': Avg('duracion'),
        'calificacion_promedio': Avg('calificacion'),
    }

    actual = agrupar_por_dia(cagadas_actual, **agregados)
    comparado = agrupar_por_dia(cagadas_comparado, **agregados)

    def lado(fila):

        return {
            'cantidad': fila.get('cantidad', 0),
            'duracion_promedio': fila.get('duracion_promedio'),
            'calificacion_promedio': fila.get('calificacion_promedio'),
        }

    return [
        {
            'id': dia_id,
            'nombre': nombre,
            'actual': lado(actual.get(dia_id, {})),
            'comparado': lado(comparado.get(dia_id, {})),
        }
        for dia_id, nombre in NOMBRES_DIAS.items()
    ]


def comparacion_horas(cagadas_actual, cagadas_comparado):
    """Las 24 horas, cada una con los datos de ambos usuarios."""

    agregados = {
        'cantidad': Count('id'),
        'duracion_promedio': Avg('duracion'),
    }

    actual = agrupar_por_hora(cagadas_actual, **agregados)
    comparado = agrupar_por_hora(cagadas_comparado, **agregados)

    def lado(fila):

        return {
            'cantidad': fila.get('cantidad', 0),
            'duracion_promedio': fila.get('duracion_promedio'),
        }

    return [
        {
            'hora': hora,
            'actual': lado(actual.get(hora, {})),
            'comparado': lado(comparado.get(hora, {})),
        }
        for hora in range(24)
    ]


def _marcar_ganadores(filas, campos):
    """
    Añade a cada fila 'ganador_<nombre>' para colorear las celdas.
    campos: {nombre: (clave del dato, solo si ambos tienen datos)}.
    """

    for fila in filas:

        for nombre, (clave, parejo) in campos.items():

            decidir = ganador_parejo if parejo else ganador

            fila[f'ganador_{nombre}'] = decidir(
                fila['actual'][clave],
                fila['comparado'][clave]
            )


def marcador(metricas):
    """Puntos de cada uno (una métrica ganada = 1) y resultado del duelo."""

    puntos_actual = sum(
        1
        for fila in metricas
        if fila['ganador'] == 'actual'
    )

    puntos_comparado = sum(
        1
        for fila in metricas
        if fila['ganador'] == 'comparado'
    )

    if puntos_actual > puntos_comparado:
        resultado = 'actual'
    elif puntos_comparado > puntos_actual:
        resultado = 'comparado'
    else:
        resultado = 'empate'

    return puntos_actual, puntos_comparado, resultado


def comparar(cagadas_actual, cagadas_comparado):
    """
    Duelo entre dos usuarios con sus cagadas PÚBLICAS: resumen, métricas
    con marcador, tablas por categoría, día y hora, máximos de las gráficas
    y perfil de cada uno. Devuelve las claves que usa comparacion.html.
    """

    resumen_actual = resumen_publico(cagadas_actual)
    resumen_comparado = resumen_publico(cagadas_comparado)

    categorias = comparacion_categorias(
        cagadas_actual,
        cagadas_comparado,
        resumen_actual['total_cagadas'] or 0,
        resumen_comparado['total_cagadas'] or 0
    )

    dias = comparacion_dias(cagadas_actual, cagadas_comparado)
    horas = comparacion_horas(cagadas_actual, cagadas_comparado)

    ubicaciones_actual = ubicaciones_usadas(cagadas_actual)
    ubicaciones_comparado = ubicaciones_usadas(cagadas_comparado)

    # Racha más larga con cagadas públicas (incluida la que está en curso)
    racha_actual = racha_mas_larga(cagadas_actual)
    racha_comparado = racha_mas_larga(cagadas_comparado)

    metricas_resumen = [
        metrica(
            '📊',
            'Cagadas públicas',
            'numero',
            resumen_actual['total_cagadas'],
            resumen_comparado['total_cagadas'],
            criterio='Más constante',
        ),
        metrica(
            '🔥',
            'Racha más larga',
            'dias',
            racha_actual,
            racha_comparado,
            criterio='Racha imparable',
        ),
        metrica(
            '⏱️',
            'Duración promedio',
            'duracion',
            resumen_actual['duracion_promedio'],
            resumen_comparado['duracion_promedio'],
            criterio='Más paciente',
        ),
        metrica(
            '🐢',
            'Duración máxima',
            'duracion',
            resumen_actual['duracion_maxima'],
            resumen_comparado['duracion_maxima'],
            criterio='Récord más largo',
        ),
        metrica(
            '⭐',
            'Calificación promedio',
            'nota',
            resumen_actual['calificacion_promedio'],
            resumen_comparado['calificacion_promedio'],
            criterio='Mejor calidad',
        ),
        metrica(
            '📍',
            'Ubicaciones usadas',
            'numero',
            ubicaciones_actual,
            ubicaciones_comparado,
            criterio='Más explorador',
        ),
        metrica(
            '🧭',
            'Mayor distancia entre lugares',
            'distancia',
            trotamundos(cagadas_actual),
            trotamundos(cagadas_comparado),
            criterio='Más trotamundos',
        ),
        metrica(
            '🕰️',
            'Tiempo total',
            'duracion',
            resumen_actual['duracion_total'],
            resumen_comparado['duracion_total'],
            criterio='Solo informativo',
            puntua=False,
        ),
    ]

    puntos_actual, puntos_comparado, resultado = marcador(
        metricas_resumen
    )

    # Ganador de cada celda de las tablas (para colorearla)
    _marcar_ganadores(categorias, {
        'cantidad': ('cantidad', False),
        'duracion': ('duracion_promedio', True),
        'calificacion': ('calificacion_promedio', True),
    })

    _marcar_ganadores(dias, {
        'cantidad': ('cantidad', False),
        'duracion': ('duracion_promedio', True),
        'calificacion': ('calificacion_promedio', True),
    })

    _marcar_ganadores(horas, {
        'cantidad': ('cantidad', False),
        'duracion': ('duracion_promedio', True),
    })

    # "Fiel a su trono" va en el perfil (solo informativo, no puntúa)
    perfil_actual = perfil(dias, horas, categorias, 'actual')
    perfil_comparado = perfil(dias, horas, categorias, 'comparado')

    perfil_actual['fidelidad'] = fidelidad(cagadas_actual)
    perfil_comparado['fidelidad'] = fidelidad(cagadas_comparado)

    return {
        'resumen_actual': resumen_actual,
        'resumen_comparado': resumen_comparado,

        'comparacion_categorias': categorias,
        'comparacion_dias': dias,
        'comparacion_horas': horas,

        'ubicaciones_actual': ubicaciones_actual,
        'ubicaciones_comparado': ubicaciones_comparado,

        'metricas_resumen': metricas_resumen,
        'puntos_actual': puntos_actual,
        'puntos_comparado': puntos_comparado,
        'resultado': resultado,

        # Máximos para escalar las gráficas (el mismo para ambos usuarios)
        'maximo_dia': max(
            max(dia['actual']['cantidad'], dia['comparado']['cantidad'])
            for dia in dias
        ),
        'maximo_hora': max(
            max(hora['actual']['cantidad'], hora['comparado']['cantidad'])
            for hora in horas
        ),

        'perfil_actual': perfil_actual,
        'perfil_comparado': perfil_comparado,
    }
