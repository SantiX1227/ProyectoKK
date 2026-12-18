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
            'racha_encendida': racha_encendida,
        }
    )