from django.shortcuts import render, redirect

from apps.cagadas.models import Cagada
from apps.cagadas.rachas import resumen_racha


def home(request):

    if not request.user.is_authenticated:
        return redirect('login')

    # Racha con todas sus cagadas (públicas y privadas), como la analítica
    racha = resumen_racha(
        Cagada.objects.filter(
            usuario=request.user
        )
    )

    return render(
        request,
        'home/landing.html',
        {
            'racha': racha,
        }
    )