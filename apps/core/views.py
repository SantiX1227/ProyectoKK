from django.conf import settings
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

    # TEMPORAL: /?ver_racha=1 deja la marca y redirige a "/", como al registrar,
    # para que recargar no repita la animación (solo con DEBUG). Borrar luego.
    if settings.DEBUG and request.GET.get('ver_racha'):
        request.session['racha_prueba'] = True
        return redirect('home')

    # La deja registrar_cagada; pop() la borra para que no se repita al recargar
    racha_encendida = (
        request.session.pop('racha_encendida', False)
        and racha['actual'] > 0
    )

    # TEMPORAL: la marca del botón de prueba sale aunque la racha esté en 0
    if request.session.pop('racha_prueba', False) and settings.DEBUG:
        racha_encendida = True

    return render(
        request,
        'home/landing.html',
        {
            'racha': racha,
            'racha_encendida': racha_encendida,
            'boton_prueba_racha': settings.DEBUG,  # TEMPORAL
        }
    )