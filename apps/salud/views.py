from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.cagadas.models import Cagada

from .presentacion import seccion_tu
from .referencias import FUENTES, TARJETAS_NORMALES
from .salud import comparar_con_referencia


@login_required
def salud(request):

    # Todas las cagadas propias (públicas y privadas), como la analítica
    comparacion = comparar_con_referencia(
        Cagada.objects.filter(
            usuario=request.user
        ),
        request.GET.get('ventana')
    )

    return render(
        request,
        'salud/salud.html',
        {
            'tarjetas': TARJETAS_NORMALES,
            'fuentes': FUENTES,
            'tu': seccion_tu(comparacion),
        }
    )