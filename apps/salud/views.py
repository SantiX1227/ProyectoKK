from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .referencias import FUENTES, TARJETAS_NORMALES


@login_required
def salud(request):

    return render(
        request,
        'salud/salud.html',
        {
            'tarjetas': TARJETAS_NORMALES,
            'fuentes': FUENTES,
        }
    )