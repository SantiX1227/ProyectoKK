from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import (
    Count,
    Avg,
    Max,
    Min,
    Sum
)
from django.db.models.functions import (
    ExtractHour,
    ExtractWeekDay,
    TruncMonth
)
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import get_user_model
from apps.cagadas.anual import resumen_anual
from apps.cagadas.models import Cagada
from apps.ubicaciones.geografia import mayor_distancia
from apps.cagadas.rachas import (
    HITOS_RACHA,
    racha_mas_larga,
    resumen_racha,
)


Usuario = get_user_model()


@login_required
def analytics(request):
    """
    Calcula y estructura las métricas de uso del usuario autenticado:
    resumen general, distribución temporal, análisis por categorías
    y analítica espacial/geográfica para renderizar el panel de estadísticas.
    """

    cagadas = Cagada.objects.filter(
        usuario=request.user
    )

    # =========================================================
    # FASE A - RESUMEN PERSONAL
    # =========================================================

    resumen = cagadas.aggregate(
        total_cagadas=Count('id'),
        duracion_total=Sum('duracion'),
        duracion_promedio=Avg('duracion'),
        cagada_mas_larga=Max('duracion'),
        cagada_mas_corta=Min('duracion'),
        calificacion_promedio=Avg('calificacion'),
        primera_cagada=Min('hora_inicio_cagada'),
        ultima_cagada=Max('hora_inicio_cagada'),
    )

    categoria_mas_usada = (
        cagadas
        .values('categorizacion')
        .annotate(
            cantidad=Count('id')
        )
        .order_by('-cantidad')
        .first()
    )

    ubicacion_mas_usada = (
        cagadas
        .filter(
            ubicacion__isnull=False
        )
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            cantidad=Count('id')
        )
        .order_by('-cantidad')
        .first()
    )

    if categoria_mas_usada:
        categoria_mas_usada_nombre = dict(
            Cagada.CATEGORIAS
        ).get(
            categoria_mas_usada['categorizacion']
        )
    else:
        categoria_mas_usada_nombre = None

    # =========================================================
    # RACHA DIARIA
    # =========================================================

    racha = resumen_racha(cagadas)

    # =========================================================
    # TU AÑO (desde el 1 de enero, públicas y privadas)
    # =========================================================

    anual = resumen_anual(cagadas)

    # =========================================================
    # FASE B - ANÁLISIS TEMPORAL
    # =========================================================

    # ---------------------------------------------------------
    # 1. CAGADAS POR DÍA DE LA SEMANA
    # ---------------------------------------------------------

    resultados_dia = (
        cagadas
        .annotate(
            dia_semana=ExtractWeekDay(
                'hora_inicio_cagada'
            )
        )
        .values('dia_semana')
        .annotate(
            cantidad=Count('id')
        )
        .order_by('dia_semana')
    )

    nombres_dias = {
        1: 'Domingo',
        2: 'Lunes',
        3: 'Martes',
        4: 'Miércoles',
        5: 'Jueves',
        6: 'Viernes',
        7: 'Sábado',
    }

    cagadas_por_dia = {
        nombre: 0
        for nombre in nombres_dias.values()
    }

    for resultado in resultados_dia:
        nombre = nombres_dias[
            resultado['dia_semana']
        ]

        cagadas_por_dia[nombre] = (
            resultado['cantidad']
        )

    # ---------------------------------------------------------
    # 2. CAGADAS POR HORA DEL DÍA
    # ---------------------------------------------------------

    resultados_hora = (
        cagadas
        .annotate(
            hora=ExtractHour(
                'hora_inicio_cagada'
            )
        )
        .values('hora')
        .annotate(
            cantidad=Count('id')
        )
        .order_by('hora')
    )

    cagadas_por_hora = {
        hora: 0
        for hora in range(24)
    }

    for resultado in resultados_hora:
        cagadas_por_hora[
            resultado['hora']
        ] = resultado['cantidad']

    # ---------------------------------------------------------
    # 3. CAGADAS POR MES
    # ---------------------------------------------------------

    cagadas_por_mes = (
        cagadas
        .annotate(
            mes=TruncMonth(
                'hora_inicio_cagada'
            )
        )
        .values('mes')
        .annotate(
            cantidad=Count('id')
        )
        .order_by('mes')
    )

    # ---------------------------------------------------------
    # 4. DURACIÓN PROMEDIO POR DÍA DE LA SEMANA
    # ---------------------------------------------------------

    resultados_duracion_dia = (
        cagadas
        .annotate(
            dia_semana=ExtractWeekDay(
                'hora_inicio_cagada'
            )
        )
        .values('dia_semana')
        .annotate(
            duracion_promedio=Avg('duracion')
        )
        .order_by('dia_semana')
    )

    duracion_promedio_por_dia = {
        nombre: None
        for nombre in nombres_dias.values()
    }

    for resultado in resultados_duracion_dia:
        nombre = nombres_dias[
            resultado['dia_semana']
        ]

        duracion_promedio_por_dia[nombre] = (
            resultado['duracion_promedio']
        )

    # ---------------------------------------------------------
    # 5. CALIFICACIÓN PROMEDIO POR DÍA DE LA SEMANA
    # ---------------------------------------------------------

    resultados_calificacion_dia = (
        cagadas
        .annotate(
            dia_semana=ExtractWeekDay(
                'hora_inicio_cagada'
            )
        )
        .values('dia_semana')
        .annotate(
            calificacion_promedio=Avg(
                'calificacion'
            )
        )
        .order_by('dia_semana')
    )

    calificacion_promedio_por_dia = {
        nombre: None
        for nombre in nombres_dias.values()
    }

    for resultado in resultados_calificacion_dia:
        nombre = nombres_dias[
            resultado['dia_semana']
        ]

        calificacion_promedio_por_dia[nombre] = (
            resultado['calificacion_promedio']
        )

    # ---------------------------------------------------------
    # 6. DURACIÓN PROMEDIO POR HORA
    # ---------------------------------------------------------

    resultados_duracion_hora = (
        cagadas
        .annotate(
            hora=ExtractHour(
                'hora_inicio_cagada'
            )
        )
        .values('hora')
        .annotate(
            duracion_promedio=Avg('duracion')
        )
        .order_by('hora')
    )

    duracion_promedio_por_hora = {
        hora: None
        for hora in range(24)
    }

    for resultado in resultados_duracion_hora:
        duracion_promedio_por_hora[
            resultado['hora']
        ] = resultado['duracion_promedio']

    # =========================================================
    # FASE C - ANÁLISIS POR CATEGORÍAS
    # =========================================================

    total_cagadas = resumen['total_cagadas']

    # ---------------------------------------------------------
    # 1-5. ESTADÍSTICAS GENERALES POR CATEGORÍA
    # ---------------------------------------------------------

    estadisticas_categoria = (
        cagadas
        .values('categorizacion')
        .annotate(
            cantidad=Count('id'),
            duracion_total=Sum('duracion'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg(
                'calificacion'
            )
        )
        .order_by('categorizacion')
    )

    nombres_categorias = dict(
        Cagada.CATEGORIAS
    )

    analitica_categorias = []

    for categoria in estadisticas_categoria:

        cantidad = categoria['cantidad']

        if total_cagadas:
            porcentaje = (
                cantidad / total_cagadas
            ) * 100
        else:
            porcentaje = 0

        analitica_categorias.append({
            'id': categoria['categorizacion'],

            'nombre': nombres_categorias.get(
                categoria['categorizacion'],
                'Categoría desconocida'
            ),

            'cantidad': cantidad,

            'porcentaje': porcentaje,

            'duracion_total': (
                categoria['duracion_total']
            ),

            'duracion_promedio': (
                categoria['duracion_promedio']
            ),

            'calificacion_promedio': (
                categoria['calificacion_promedio']
            ),
        })

    # ---------------------------------------------------------
    # 6. CATEGORÍA CON MAYOR DURACIÓN PROMEDIO
    # ---------------------------------------------------------

    categoria_mayor_duracion = (
        cagadas
        .values('categorizacion')
        .annotate(
            duracion_promedio=Avg('duracion')
        )
        .order_by(
            '-duracion_promedio'
        )
        .first()
    )

    if categoria_mayor_duracion:

        categoria_mayor_duracion_nombre = (
            nombres_categorias.get(
                categoria_mayor_duracion[
                    'categorizacion'
                ],
                'Categoría desconocida'
            )
        )

        categoria_mayor_duracion_valor = (
            categoria_mayor_duracion[
                'duracion_promedio'
            ]
        )

    else:

        categoria_mayor_duracion_nombre = None
        categoria_mayor_duracion_valor = None

    # ---------------------------------------------------------
    # 7. CATEGORÍA MÁS FRECUENTE
    # ---------------------------------------------------------

    categoria_mas_frecuente = (
        cagadas
        .values('categorizacion')
        .annotate(
            cantidad=Count('id')
        )
        .order_by('-cantidad')
        .first()
    )

    if categoria_mas_frecuente:

        categoria_mas_frecuente_nombre = (
            nombres_categorias.get(
                categoria_mas_frecuente[
                    'categorizacion'
                ],
                'Categoría desconocida'
            )
        )

        categoria_mas_frecuente_cantidad = (
            categoria_mas_frecuente['cantidad']
        )

    else:

        categoria_mas_frecuente_nombre = None
        categoria_mas_frecuente_cantidad = None

    # ---------------------------------------------------------
    # 8. CATEGORÍA MEJOR CALIFICADA
    # ---------------------------------------------------------

    categoria_mejor_calificada = (
        cagadas
        .values('categorizacion')
        .annotate(
            calificacion_promedio=Avg(
                'calificacion'
            )
        )
        .order_by(
            '-calificacion_promedio'
        )
        .first()
    )

    if categoria_mejor_calificada:

        categoria_mejor_calificada_nombre = (
            nombres_categorias.get(
                categoria_mejor_calificada[
                    'categorizacion'
                ],
                'Categoría desconocida'
            )
        )

        categoria_mejor_calificada_valor = (
            categoria_mejor_calificada[
                'calificacion_promedio'
            ]
        )

    else:

        categoria_mejor_calificada_nombre = None
        categoria_mejor_calificada_valor = None

    # ---------------------------------------------------------
    # 9. CATEGORÍA PEOR CALIFICADA
    # ---------------------------------------------------------

    categoria_peor_calificada = (
        cagadas
        .values('categorizacion')
        .annotate(
            calificacion_promedio=Avg(
                'calificacion'
            )
        )
        .order_by(
            'calificacion_promedio'
        )
        .first()
    )

    if categoria_peor_calificada:

        categoria_peor_calificada_nombre = (
            nombres_categorias.get(
                categoria_peor_calificada[
                    'categorizacion'
                ],
                'Categoría desconocida'
            )
        )

        categoria_peor_calificada_valor = (
            categoria_peor_calificada[
                'calificacion_promedio'
            ]
        )

    else:

        categoria_peor_calificada_nombre = None
        categoria_peor_calificada_valor = None

    # ---------------------------------------------------------
    # 10. DISTRIBUCIÓN DE CALIFICACIONES
    # ---------------------------------------------------------

    distribucion_calificaciones = (
        cagadas
        .values(
            'categorizacion',
            'calificacion'
        )
        .annotate(
            cantidad=Count('id')
        )
        .order_by(
            'categorizacion',
            'calificacion'
        )
    )

    distribucion_por_categoria = {}

    for resultado in distribucion_calificaciones:

        categoria_id = resultado[
            'categorizacion'
        ]

        if categoria_id not in (
            distribucion_por_categoria
        ):
            distribucion_por_categoria[
                categoria_id
            ] = []

        distribucion_por_categoria[
            categoria_id
        ].append({
            'calificacion': (
                resultado['calificacion']
            ),
            'cantidad': (
                resultado['cantidad']
            ),
        })

    # =========================================================
    # FASE D - ANALÍTICA ESPACIAL
    # =========================================================

    estadisticas_ubicacion = (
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
            calificacion_promedio=Avg('calificacion')
        )
        .order_by('-cantidad')
    )

    analitica_ubicaciones = []

    for ubicacion in estadisticas_ubicacion:
        cantidad = ubicacion['cantidad']

        if total_cagadas:
            porcentaje = (cantidad / total_cagadas) * 100
        else:
            porcentaje = 0

        analitica_ubicaciones.append({
            'id': ubicacion['ubicacion'],
            'nombre': ubicacion['ubicacion__nombre'],
            'cantidad': cantidad,
            'porcentaje': porcentaje,
            'duracion_total': ubicacion['duracion_total'],
            'duracion_promedio': ubicacion['duracion_promedio'],
            'calificacion_promedio': ubicacion['calificacion_promedio'],
            'latitud': ubicacion['ubicacion__latitud'],
            'longitud': ubicacion['ubicacion__longitud'],
        })

    ubicacion_mas_utilizada = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            cantidad=Count('id')
        )
        .order_by('-cantidad')
        .first()
    )

    if ubicacion_mas_utilizada:
        ubicacion_mas_utilizada_nombre = (
            ubicacion_mas_utilizada['ubicacion__nombre']
        )
        ubicacion_mas_utilizada_cantidad = (
            ubicacion_mas_utilizada['cantidad']
        )
    else:
        ubicacion_mas_utilizada_nombre = None
        ubicacion_mas_utilizada_cantidad = None

    ubicacion_mayor_duracion = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            duracion_promedio=Avg('duracion')
        )
        .order_by('-duracion_promedio')
        .first()
    )

    if ubicacion_mayor_duracion:
        ubicacion_mayor_duracion_nombre = (
            ubicacion_mayor_duracion['ubicacion__nombre']
        )
        ubicacion_mayor_duracion_valor = (
            ubicacion_mayor_duracion['duracion_promedio']
        )
    else:
        ubicacion_mayor_duracion_nombre = None
        ubicacion_mayor_duracion_valor = None

    ubicacion_menor_duracion = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            duracion_promedio=Avg('duracion')
        )
        .order_by('duracion_promedio')
        .first()
    )

    if ubicacion_menor_duracion:
        ubicacion_menor_duracion_nombre = (
            ubicacion_menor_duracion['ubicacion__nombre']
        )
        ubicacion_menor_duracion_valor = (
            ubicacion_menor_duracion['duracion_promedio']
        )
    else:
        ubicacion_menor_duracion_nombre = None
        ubicacion_menor_duracion_valor = None

    ubicacion_mejor_calificada = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            calificacion_promedio=Avg('calificacion')
        )
        .order_by('-calificacion_promedio')
        .first()
    )

    if ubicacion_mejor_calificada:
        ubicacion_mejor_calificada_nombre = (
            ubicacion_mejor_calificada['ubicacion__nombre']
        )
        ubicacion_mejor_calificada_valor = (
            ubicacion_mejor_calificada['calificacion_promedio']
        )
    else:
        ubicacion_mejor_calificada_nombre = None
        ubicacion_mejor_calificada_valor = None

    ubicacion_peor_calificada = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            calificacion_promedio=Avg('calificacion')
        )
        .order_by('calificacion_promedio')
        .first()
    )

    if ubicacion_peor_calificada:
        ubicacion_peor_calificada_nombre = (
            ubicacion_peor_calificada['ubicacion__nombre']
        )
        ubicacion_peor_calificada_valor = (
            ubicacion_peor_calificada['calificacion_promedio']
        )
    else:
        ubicacion_peor_calificada_nombre = None
        ubicacion_peor_calificada_valor = None

    ubicacion_mayor_tiempo = (
        cagadas
        .filter(ubicacion__isnull=False)
        .values(
            'ubicacion',
            'ubicacion__nombre'
        )
        .annotate(
            duracion_total=Sum('duracion')
        )
        .order_by('-duracion_total')
        .first()
    )

    if ubicacion_mayor_tiempo:
        ubicacion_mayor_tiempo_nombre = (
            ubicacion_mayor_tiempo['ubicacion__nombre']
        )
        ubicacion_mayor_tiempo_valor = (
            ubicacion_mayor_tiempo['duracion_total']
        )
    else:
        ubicacion_mayor_tiempo_nombre = None
        ubicacion_mayor_tiempo_valor = None

    # =========================================================
    # USUARIOS DISPONIBLES PARA COMPARACIÓN
    # =========================================================
    usuarios_comparables = (
        Usuario.objects
        .filter(is_active=True)
        .exclude(id=request.user.id)
        .order_by('username')
    )

    # =========================================================
    # MÁXIMOS PARA ESCALAR LOS GRÁFICOS
    # =========================================================

    maximo_por_dia = max(
        cagadas_por_dia.values()
    )

    maximo_por_hora = max(
        cagadas_por_hora.values()
    )

    maximo_por_mes = max(
        (resultado['cantidad'] for resultado in cagadas_por_mes),
        default=0
    )

    # =========================================================
    # CONTEXTO ANALYTICS INDIVIDUAL
    # =========================================================

    contexto = {
        # Fase A
        'resumen': resumen,
        'categoria_mas_usada': (
            categoria_mas_usada_nombre
        ),
        'ubicacion_mas_usada': (
            ubicacion_mas_usada[
                'ubicacion__nombre'
            ]
            if ubicacion_mas_usada
            else None
        ),

        # Fase B
        'cagadas_por_dia': cagadas_por_dia,
        'cagadas_por_hora': cagadas_por_hora,
        'cagadas_por_mes': cagadas_por_mes,
        'maximo_por_dia': maximo_por_dia,
        'maximo_por_hora': maximo_por_hora,
        'maximo_por_mes': maximo_por_mes,
        'duracion_promedio_por_dia': (
            duracion_promedio_por_dia
        ),
        'calificacion_promedio_por_dia': (
            calificacion_promedio_por_dia
        ),
        'duracion_promedio_por_hora': (
            duracion_promedio_por_hora
        ),

        # Fase C
        'analitica_categorias': (
            analitica_categorias
        ),
        'categoria_mayor_duracion_nombre': (
            categoria_mayor_duracion_nombre
        ),
        'categoria_mayor_duracion_valor': (
            categoria_mayor_duracion_valor
        ),
        'categoria_mas_frecuente_nombre': (
            categoria_mas_frecuente_nombre
        ),
        'categoria_mas_frecuente_cantidad': (
            categoria_mas_frecuente_cantidad
        ),
        'categoria_mejor_calificada_nombre': (
            categoria_mejor_calificada_nombre
        ),
        'categoria_mejor_calificada_valor': (
            categoria_mejor_calificada_valor
        ),
        'categoria_peor_calificada_nombre': (
            categoria_peor_calificada_nombre
        ),
        'categoria_peor_calificada_valor': (
            categoria_peor_calificada_valor
        ),
        'distribucion_por_categoria': (
            distribucion_por_categoria
        ),

        # Fase D
        'analitica_ubicaciones': analitica_ubicaciones,
        'ubicacion_mas_utilizada_nombre': ubicacion_mas_utilizada_nombre,
        'ubicacion_mas_utilizada_cantidad': ubicacion_mas_utilizada_cantidad,
        'ubicacion_mayor_duracion_nombre': ubicacion_mayor_duracion_nombre,
        'ubicacion_mayor_duracion_valor': ubicacion_mayor_duracion_valor,
        'ubicacion_menor_duracion_nombre': ubicacion_menor_duracion_nombre,
        'ubicacion_menor_duracion_valor': ubicacion_menor_duracion_valor,
        'ubicacion_mejor_calificada_nombre': ubicacion_mejor_calificada_nombre,
        'ubicacion_mejor_calificada_valor': ubicacion_mejor_calificada_valor,
        'ubicacion_peor_calificada_nombre': ubicacion_peor_calificada_nombre,
        'ubicacion_peor_calificada_valor': ubicacion_peor_calificada_valor,
        'ubicacion_mayor_tiempo_nombre': ubicacion_mayor_tiempo_nombre,
        'ubicacion_mayor_tiempo_valor': ubicacion_mayor_tiempo_valor,

        #Fase E
        'usuarios_comparables': usuarios_comparables,
        # Racha
        'racha': racha,
        'hitos_racha': HITOS_RACHA,
        # Tu año
        'anual': anual,
    }

    return render(
        request,
        'analytics/analytics.html',
        contexto
    )


# =========================================================
# UTILIDADES DE LA COMPARACIÓN
# =========================================================

def _a_numero(valor):
    """
    Convierte timedelta, Decimal o int en un número comparable.
    None se mantiene como None (sin datos).
    """

    if valor is None:
        return None

    if isinstance(valor, timedelta):
        return valor.total_seconds()

    return float(valor)


def _ganador(valor_actual, valor_comparado, mayor_gana=True):
    """
    Devuelve 'actual', 'comparado', 'empate' o None (ninguno tiene datos).
    Si solo uno tiene datos, gana ese.
    """

    actual = _a_numero(valor_actual)
    comparado = _a_numero(valor_comparado)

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


def _ganador_parejo(valor_actual, valor_comparado, mayor_gana=True):
    """
    Como _ganador, pero solo hay ganador si ambos tienen datos
    (para días, horas o categorías donde uno no participó).
    """

    if valor_actual is None or valor_comparado is None:
        return None

    return _ganador(
        valor_actual,
        valor_comparado,
        mayor_gana
    )


def _reparto(valor_actual, valor_comparado):
    """
    Porcentaje (0-100) de la barra de duelo que corresponde
    al usuario actual. 50 si ninguno tiene datos.
    """

    actual = _a_numero(valor_actual) or 0
    comparado = _a_numero(valor_comparado) or 0

    total = actual + comparado

    if not total:
        return 50

    return round(
        actual / total * 100
    )


def _metrica(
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
        ganador = _ganador(
            valor_actual,
            valor_comparado,
            mayor_gana
        )
    else:
        ganador = None

    return {
        'icono': icono,
        'nombre': nombre,
        'tipo': tipo,
        'actual': valor_actual,
        'comparado': valor_comparado,
        'criterio': criterio,
        'puntua': puntua,
        'ganador': ganador,
        'reparto': _reparto(
            valor_actual,
            valor_comparado
        ),
    }


def _favorito(elementos, lado):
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


def _perfil(comparacion_dias, comparacion_horas, comparacion_categorias, lado):
    """
    Día favorito, hora pico y categoría favorita de un lado.
    """

    dia = _favorito(comparacion_dias, lado)
    hora = _favorito(comparacion_horas, lado)
    categoria = _favorito(comparacion_categorias, lado)

    return {
        'dia': dia['nombre'] if dia else None,
        'hora': f"{hora['hora']:02d}:00" if hora else None,
        'categoria': categoria['nombre'] if categoria else None,
    }


def _trotamundos(cagadas):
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


def _fidelidad(cagadas):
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

    favorito = (
        con_lugar
        .values('ubicacion')
        .annotate(cantidad=Count('id'))
        .order_by('-cantidad')
        .first()
    )

    return round(
        favorito['cantidad'] * 100 / total
    )


# =========================================================
# FASE E - ANÁLISIS DE COMPARACIÓN ENTRE USUARIOS
# =========================================================
@login_required
def analytics_comparacion(request, usuario_id):
    """
    Compara las métricas públicas de uso entre el usuario autenticado
    y otro usuario seleccionado (resumen, categorías, temporalidad y ubicaciones).
    """

    usuario_actual = request.user

    # Solo usuarios activos, como en la lista de rivales (también por URL directa)
    usuario_comparado = get_object_or_404(
        Usuario,
        id=usuario_id,
        is_active=True
    )

    # No permitimos compararse contra uno mismo
    if usuario_comparado.id == usuario_actual.id:
        return redirect('analytics')

    # ==========================================
    # DATOS PÚBLICOS DE AMBOS USUARIOS
    # ==========================================

    cagadas_actual = Cagada.objects.filter(
        usuario=usuario_actual,
        visible_para_otros=True
    )

    cagadas_comparado = Cagada.objects.filter(
        usuario=usuario_comparado,
        visible_para_otros=True
    )

    # ==========================================
    # RESUMEN GENERAL
    # ==========================================

    resumen_actual = cagadas_actual.aggregate(
        total_cagadas=Count('id'),
        duracion_total=Sum('duracion'),
        duracion_promedio=Avg('duracion'),
        duracion_maxima=Max('duracion'),
        calificacion_promedio=Avg('calificacion'),
    )

    resumen_comparado = cagadas_comparado.aggregate(
        total_cagadas=Count('id'),
        duracion_total=Sum('duracion'),
        duracion_promedio=Avg('duracion'),
        duracion_maxima=Max('duracion'),
        calificacion_promedio=Avg('calificacion'),
    )
    # ==========================================
    # CATEGORÍAS
    # ==========================================

    estadisticas_actual = (
        cagadas_actual
        .values('categorizacion')
        .annotate(
            cantidad=Count('id'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
    )

    estadisticas_comparado = (
        cagadas_comparado
        .values('categorizacion')
        .annotate(
            cantidad=Count('id'),
            duracion_promedio=Avg('duracion'),
            calificacion_promedio=Avg('calificacion'),
        )
    )

    categorias_actual = {
        item['categorizacion']: item
        for item in estadisticas_actual
    }

    categorias_comparado = {
        item['categorizacion']: item
        for item in estadisticas_comparado
    }

    nombres_categorias = dict(Cagada.CATEGORIAS)

    comparacion_categorias = []

    total_actual = resumen_actual['total_cagadas'] or 0
    total_comparado = resumen_comparado['total_cagadas'] or 0

    for categoria_id, nombre in nombres_categorias.items():

        actual = categorias_actual.get(categoria_id, {})
        comparado = categorias_comparado.get(categoria_id, {})

        cantidad_actual = actual.get('cantidad', 0)
        cantidad_comparado = comparado.get('cantidad', 0)

        comparacion_categorias.append({
            'id': categoria_id,
            'nombre': nombre,

            'actual': {
                'cantidad': cantidad_actual,
                'porcentaje': (
                    cantidad_actual / total_actual * 100
                    if total_actual else 0
                ),
                'duracion_promedio': actual.get(
                    'duracion_promedio'
                ),
                'calificacion_promedio': actual.get(
                    'calificacion_promedio'
                ),
            },

            'comparado': {
                'cantidad': cantidad_comparado,
                'porcentaje': (
                    cantidad_comparado / total_comparado * 100
                    if total_comparado else 0
                ),
                'duracion_promedio': comparado.get(
                    'duracion_promedio'
                ),
                'calificacion_promedio': comparado.get(
                    'calificacion_promedio'
                ),
            }
        })

    # ==========================================
    # TEMPORAL
    # ==========================================

    def datos_temporales(cagadas):

        por_dia = (
            cagadas
            .annotate(dia=ExtractWeekDay('hora_inicio_cagada'))
            .values('dia')
            .annotate(
                cantidad=Count('id'),
                duracion_promedio=Avg('duracion'),
                calificacion_promedio=Avg('calificacion'),
            )
            .order_by('dia')
        )

        por_hora = (
            cagadas
            .annotate(hora=ExtractHour('hora_inicio_cagada'))
            .values('hora')
            .annotate(
                cantidad=Count('id'),
                duracion_promedio=Avg('duracion'),
            )
            .order_by('hora')
        )

        return {
            'por_dia': {
                item['dia']: item
                for item in por_dia
            },
            'por_hora': {
                item['hora']: item
                for item in por_hora
            },
        }

    temporal_actual = datos_temporales(cagadas_actual)
    temporal_comparado = datos_temporales(cagadas_comparado)

    # ==========================================
    # COMPARACIÓN POR DÍA
    # ==========================================

    nombres_dias = {
        1: 'Domingo',
        2: 'Lunes',
        3: 'Martes',
        4: 'Miércoles',
        5: 'Jueves',
        6: 'Viernes',
        7: 'Sábado',
    }

    comparacion_dias = []

    for dia_id, nombre in nombres_dias.items():

        actual = temporal_actual['por_dia'].get(dia_id, {})
        comparado = temporal_comparado['por_dia'].get(dia_id, {})

        comparacion_dias.append({
            'id': dia_id,
            'nombre': nombre,

            'actual': {
                'cantidad': actual.get('cantidad', 0),
                'duracion_promedio': actual.get(
                    'duracion_promedio'
                ),
                'calificacion_promedio': actual.get(
                    'calificacion_promedio'
                ),
            },

            'comparado': {
                'cantidad': comparado.get('cantidad', 0),
                'duracion_promedio': comparado.get(
                    'duracion_promedio'
                ),
                'calificacion_promedio': comparado.get(
                    'calificacion_promedio'
                ),
            }
        })

    # ==========================================
    # COMPARACIÓN POR HORA
    # ==========================================

    comparacion_horas = []

    for hora in range(24):

        actual = temporal_actual['por_hora'].get(hora, {})
        comparado = temporal_comparado['por_hora'].get(hora, {})

        comparacion_horas.append({
            'hora': hora,

            'actual': {
                'cantidad': actual.get('cantidad', 0),
                'duracion_promedio': actual.get(
                    'duracion_promedio'
                ),
            },

            'comparado': {
                'cantidad': comparado.get('cantidad', 0),
                'duracion_promedio': comparado.get(
                    'duracion_promedio'
                ),
            }
        })

    # ==========================================
    # UBICACIONES
    # ==========================================
    # Solamente contamos cuántas ubicaciones públicas
    # diferentes utiliza cada usuario.
    #
    # NO enviamos nombres ni coordenadas del otro usuario.

    ubicaciones_actual = (
        cagadas_actual
        .filter(ubicacion__isnull=False)
        .values('ubicacion')
        .distinct()
        .count()
    )

    ubicaciones_comparado = (
        cagadas_comparado
        .filter(ubicacion__isnull=False)
        .values('ubicacion')
        .distinct()
        .count()
    )

    # Trotamundos (puntúa) y fidelidad a su trono (solo informativo):
    # se envían una distancia y un porcentaje, nunca lugares.
    trotamundos_actual = _trotamundos(cagadas_actual)
    trotamundos_comparado = _trotamundos(cagadas_comparado)

    fidelidad_actual = _fidelidad(cagadas_actual)
    fidelidad_comparado = _fidelidad(cagadas_comparado)

    # Racha más larga con cagadas públicas (incluida la que está en curso)
    racha_actual = racha_mas_larga(cagadas_actual)
    racha_comparado = racha_mas_larga(cagadas_comparado)

    usuarios_comparables = (
        Usuario.objects
        .filter(is_active=True)
        .exclude(id=request.user.id)
        .order_by('username')
    )

    # ==========================================
    # DUELO: GANADORES Y MARCADOR
    # ==========================================

    metricas_resumen = [
        _metrica(
            '📊',
            'Cagadas públicas',
            'numero',
            resumen_actual['total_cagadas'],
            resumen_comparado['total_cagadas'],
            criterio='Más constante',
        ),
        _metrica(
            '🔥',
            'Racha más larga',
            'dias',
            racha_actual,
            racha_comparado,
            criterio='Racha imparable',
        ),
        _metrica(
            '⏱️',
            'Duración promedio',
            'duracion',
            resumen_actual['duracion_promedio'],
            resumen_comparado['duracion_promedio'],
            criterio='Más paciente',
        ),
        _metrica(
            '🐢',
            'Duración máxima',
            'duracion',
            resumen_actual['duracion_maxima'],
            resumen_comparado['duracion_maxima'],
            criterio='Récord más largo',
        ),
        _metrica(
            '⭐',
            'Calificación promedio',
            'nota',
            resumen_actual['calificacion_promedio'],
            resumen_comparado['calificacion_promedio'],
            criterio='Mejor calidad',
        ),
        _metrica(
            '📍',
            'Ubicaciones usadas',
            'numero',
            ubicaciones_actual,
            ubicaciones_comparado,
            criterio='Más explorador',
        ),
        _metrica(
            '🧭',
            'Mayor distancia entre lugares',
            'distancia',
            trotamundos_actual,
            trotamundos_comparado,
            criterio='Más trotamundos',
        ),
        _metrica(
            '🕰️',
            'Tiempo total',
            'duracion',
            resumen_actual['duracion_total'],
            resumen_comparado['duracion_total'],
            criterio='Solo informativo',
            puntua=False,
        ),
    ]

    puntos_actual = sum(
        1
        for metrica in metricas_resumen
        if metrica['ganador'] == 'actual'
    )

    puntos_comparado = sum(
        1
        for metrica in metricas_resumen
        if metrica['ganador'] == 'comparado'
    )

    if puntos_actual > puntos_comparado:
        resultado = 'actual'
    elif puntos_comparado > puntos_actual:
        resultado = 'comparado'
    else:
        resultado = 'empate'

    # Ganador de cada celda de las tablas (para colorearla)
    for categoria in comparacion_categorias:
        categoria['ganador_cantidad'] = _ganador(
            categoria['actual']['cantidad'],
            categoria['comparado']['cantidad']
        )
        categoria['ganador_duracion'] = _ganador_parejo(
            categoria['actual']['duracion_promedio'],
            categoria['comparado']['duracion_promedio']
        )
        categoria['ganador_calificacion'] = _ganador_parejo(
            categoria['actual']['calificacion_promedio'],
            categoria['comparado']['calificacion_promedio']
        )

    for dia in comparacion_dias:
        dia['ganador_cantidad'] = _ganador(
            dia['actual']['cantidad'],
            dia['comparado']['cantidad']
        )
        dia['ganador_duracion'] = _ganador_parejo(
            dia['actual']['duracion_promedio'],
            dia['comparado']['duracion_promedio']
        )
        dia['ganador_calificacion'] = _ganador_parejo(
            dia['actual']['calificacion_promedio'],
            dia['comparado']['calificacion_promedio']
        )

    for hora in comparacion_horas:
        hora['ganador_cantidad'] = _ganador(
            hora['actual']['cantidad'],
            hora['comparado']['cantidad']
        )
        hora['ganador_duracion'] = _ganador_parejo(
            hora['actual']['duracion_promedio'],
            hora['comparado']['duracion_promedio']
        )

    # Máximos para escalar los gráficos (el mismo para ambos usuarios)
    maximo_dia = max(
        max(dia['actual']['cantidad'], dia['comparado']['cantidad'])
        for dia in comparacion_dias
    )

    maximo_hora = max(
        max(hora['actual']['cantidad'], hora['comparado']['cantidad'])
        for hora in comparacion_horas
    )

    perfil_actual = _perfil(
        comparacion_dias,
        comparacion_horas,
        comparacion_categorias,
        'actual'
    )

    perfil_comparado = _perfil(
        comparacion_dias,
        comparacion_horas,
        comparacion_categorias,
        'comparado'
    )

    perfil_actual['fidelidad'] = fidelidad_actual
    perfil_comparado['fidelidad'] = fidelidad_comparado

    # ==========================================
    # CONTEXTO COMPARACIÓN
    # ==========================================

    context = {
        'usuario_actual': usuario_actual,
        'usuario_comparado': usuario_comparado,

        'resumen_actual': resumen_actual,
        'resumen_comparado': resumen_comparado,

        'comparacion_categorias': comparacion_categorias,

        'comparacion_dias': comparacion_dias,
        'comparacion_horas': comparacion_horas,

        'ubicaciones_actual': ubicaciones_actual,
        'ubicaciones_comparado': ubicaciones_comparado,

        'usuarios_comparables': usuarios_comparables,

        'metricas_resumen': metricas_resumen,
        'puntos_actual': puntos_actual,
        'puntos_comparado': puntos_comparado,
        'resultado': resultado,

        'maximo_dia': maximo_dia,
        'maximo_hora': maximo_hora,

        'perfil_actual': perfil_actual,
        'perfil_comparado': perfil_comparado,
    }

    return render(
        request,
        'analytics/comparacion.html',
        context
    )