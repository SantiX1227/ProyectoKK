from django.http import HttpResponse
from django.shortcuts import render, redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.analytics.insights import generar_insights
from apps.cagadas.anual import resumen_anual
from apps.cagadas.models import Cagada
from apps.cagadas.rachas import resumen_racha

@require_safe
@never_cache
def despierta(request):
    """
    Página mínima que un servicio externo visita cada pocos minutos para que
    Render no duerma la app. No usa la base de datos: así Neon sí descansa.
    """

    return HttpResponse(
        'Aquí seguimos, cagando.',
        content_type='text/plain; charset=utf-8'
    )


def home(request):

    if not request.user.is_authenticated:
        return redirect('login')

    # Racha y año con todas sus cagadas (públicas y privadas), como la analítica
    cagadas = Cagada.objects.filter(
        usuario=request.user
    )

    racha = resumen_racha(cagadas)

    anual = resumen_anual(cagadas)

    # El primer insight de la analítica (el más fuerte de la familia más
    # importante); None si aún no hay ninguno
    insights = generar_insights(cagadas)['insights']

    # La deja registrar_cagada; pop() la borra para que no se repita al recargar
    racha_encendida = (
        request.session.pop('racha_encendida', False)
        and racha['actual'] > 0
    )

    return render(
        request,
        'home/landing.html',
        {
            'racha': racha,
            'anual': anual,
            'insight': insights[0] if insights else None,
            'racha_encendida': racha_encendida,
        }
    )
