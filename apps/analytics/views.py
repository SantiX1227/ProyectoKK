from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import get_user_model
from apps.cagadas.anual import resumen_anual
from apps.cagadas.models import Cagada
from apps.cagadas.rachas import (
    HITOS_RACHA,
    resumen_racha,
)

from . import services
from .evolucion import evolucion
from .insights import generar_insights


Usuario = get_user_model()


@login_required
def analytics(request):
    """
    Panel de estadísticas del usuario autenticado (todas sus cagadas):
    resumen, racha, año, análisis temporal, por categorías y espacial.
    Los cálculos están en services.py.
    """

    cagadas = Cagada.objects.filter(
        usuario=request.user
    )

    resumen = services.resumen_personal(cagadas)

    total_cagadas = resumen['total_cagadas']

    temporal = services.analitica_temporal(cagadas)

    categorias = services.analitica_categorias(
        cagadas,
        total_cagadas
    )

    espacial = services.analitica_espacial(
        cagadas,
        total_cagadas
    )

    contexto = {
        # Frases automáticas con lo más llamativo (arriba de todo)
        'insights': generar_insights(cagadas),

        # Fase A (la más usada es la misma que la más frecuente de las fases C y D)
        'resumen': resumen,
        'categoria_mas_usada': categorias['categoria_mas_frecuente_nombre'],
        'ubicacion_mas_usada': espacial['ubicacion_mas_utilizada_nombre'],

        # Fases B, C y D
        **temporal,
        'evolucion': evolucion(
            cagadas,
            request.GET.get('evolucion')
        ),
        **categorias,
        **espacial,

        # Fase E: rivales para el selector de comparación
        'usuarios_comparables': services.usuarios_comparables(
            request.user
        ),

        # Racha y «Tu año»
        'racha': resumen_racha(cagadas),
        'hitos_racha': HITOS_RACHA,
        'anual': resumen_anual(cagadas),
    }

    return render(
        request,
        'analytics/analytics.html',
        contexto
    )


# =========================================================
# FASE E - ANÁLISIS DE COMPARACIÓN ENTRE USUARIOS
# =========================================================
@login_required
def analytics_comparacion(request, usuario_id):
    """
    Duelo entre el usuario autenticado y otro usuario activo, solo con las
    cagadas públicas de ambos. Los cálculos están en services.comparar().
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

    cagadas_actual = Cagada.objects.filter(
        usuario=usuario_actual,
        visible_para_otros=True
    )

    cagadas_comparado = Cagada.objects.filter(
        usuario=usuario_comparado,
        visible_para_otros=True
    )

    contexto = {
        'usuario_actual': usuario_actual,
        'usuario_comparado': usuario_comparado,

        'usuarios_comparables': services.usuarios_comparables(
            usuario_actual
        ),

        **services.comparar(
            cagadas_actual,
            cagadas_comparado
        ),
    }

    return render(
        request,
        'analytics/comparacion.html',
        contexto
    )
