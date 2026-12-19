from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import F, Q
from apps.core.templatetags.formato import duracion as formatear_duracion
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .colores import familia_color
from .forms import CagadaForm, EditarCagadaForm, HistorialFiltroForm
from .models import Cagada
from .rachas import resumen_racha
from . import cronometro

@login_required
def registrar_cagada(request):

    if request.method == 'POST':

        # Las horas las apuntó el servidor al pulsar Iniciar y Terminar
        form = CagadaForm(
            request.POST,
            usuario=request.user,
            horas=cronometro.leer(request.session)
        )

        if form.is_valid():

            cagada = form.save(
                commit=False
            )

            cagada.usuario = request.user

            # Racha antes y después de guardar: si sube, la landing lo celebra
            cagadas_usuario = Cagada.objects.filter(
                usuario=request.user
            )

            racha_antes = resumen_racha(cagadas_usuario)['actual']

            cagada.save()

            racha_despues = resumen_racha(cagadas_usuario)['actual']

            if racha_despues > racha_antes:
                request.session['racha_encendida'] = True

            # Registrada: el cronómetro vuelve a cero para la próxima
            cronometro.reiniciar(request.session)

            messages.success(
                request,
                f'Tu cagada quedó registrada.'
            )

            return redirect('home')

        return _pagina_registrar(
            request,
            form
        )

    datos_guardados = request.session.pop(
        'cagada_borrador',
        None
    )

    ubicacion_seleccionada = request.session.pop(
        'cagada_ubicacion_seleccionada',
        None
    )

    if datos_guardados:

        form = CagadaForm(
            initial=datos_guardados,
            usuario=request.user
        )

        if ubicacion_seleccionada:

            form.initial['ubicacion'] = (
                ubicacion_seleccionada
            )

    else:

        form = CagadaForm(
            usuario=request.user
        )

    return _pagina_registrar(
        request,
        form
    )


def _pagina_registrar(request, form):
    """
    Página de registro con el estado del cronómetro que guarda el servidor:
    `cronometro` (datetimes, para pintar sin JS) y `cronometro_json`
    (para cagadas.js, con la hora del servidor para corregir el desfase).
    """

    estado = cronometro.leer(request.session)

    duracion = None

    if estado['final']:
        duracion = estado['final'] - estado['inicio']

    return render(
        request,
        'cagadas/registrar.html',
        {
            'form': form,
            'cronometro': {
                **estado,
                'duracion': duracion,
            },
            'cronometro_json': cronometro.a_json(estado),
        }
    )

# =========================================================
# CRONÓMETRO: el servidor apunta las horas (cronometro.py)
# =========================================================

def _respuesta_cronometro(request, estado):
    """
    Con JavaScript (cagadas.js): JSON con el estado.
    Sin JavaScript: el botón envía todo el formulario; se guarda como
    borrador (igual que «Añadir nueva ubicación») y se vuelve al registro.
    """

    if 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({
            'ok': True,
            **cronometro.a_json(estado),
        })

    borrador = request.POST.dict()

    borrador.pop(
        'csrfmiddlewaretoken',
        None
    )

    if borrador:
        request.session['cagada_borrador'] = borrador

    return redirect('registrar_cagada')


@login_required
@require_POST
def cronometro_iniciar(request):

    estado = cronometro.iniciar(
        request.session
    )

    return _respuesta_cronometro(
        request,
        estado
    )


@login_required
@require_POST
def cronometro_terminar(request):

    estado = cronometro.terminar(
        request.session
    )

    if estado is None:

        if 'application/json' in request.headers.get('Accept', ''):
            return JsonResponse(
                {
                    'ok': False,
                    'error': 'Primero inicia la cagada.',
                },
                status=400
            )

        messages.warning(
            request,
            'Primero inicia la cagada.'
        )

        return redirect('registrar_cagada')

    return _respuesta_cronometro(
        request,
        estado
    )


@login_required
@require_POST
def cronometro_reiniciar(request):

    cronometro.reiniciar(
        request.session
    )

    return _respuesta_cronometro(
        request,
        cronometro.leer(request.session)
    )


# Órdenes del historial: valor de ?orden= → (texto del selector, orden de la consulta).
# El segundo criterio desempata con la más reciente.
ORDENES_HISTORIAL = {
    'recientes': (
        'Más recientes primero',
        [F('hora_inicio_cagada').desc(), F('id').desc()]
    ),
    'antiguas': (
        'Más antiguas primero',
        [F('hora_inicio_cagada').asc(), F('id').asc()]
    ),
    'largas': (
        'Más largas primero',
        [F('duracion').desc(nulls_last=True), F('hora_inicio_cagada').desc()]
    ),
    'mejor_nota': (
        'Mejor nota primero',
        [F('calificacion').desc(), F('hora_inicio_cagada').desc()]
    ),
}

ORDEN_HISTORIAL_POR_DEFECTO = 'recientes'


@login_required
def historial_cagadas(request):

    orden = request.GET.get(
        'orden',
        ORDEN_HISTORIAL_POR_DEFECTO
    )

    # Un valor desconocido (URL escrita a mano) vuelve al orden por defecto
    if orden not in ORDENES_HISTORIAL:
        orden = ORDEN_HISTORIAL_POR_DEFECTO

    todas = Cagada.objects.filter(
        usuario=request.user
    )

    cagadas = todas.select_related(
        'ubicacion'
    ).order_by(
        *ORDENES_HISTORIAL[orden][1]
    )

    # Filtros: los campos no válidos no aparecen en cleaned_data y se ignoran
    filtro_form = HistorialFiltroForm(request.GET)
    filtro_form.is_valid()
    filtros = filtro_form.cleaned_data

    if filtros.get('buscar'):
        cagadas = cagadas.filter(
            Q(observaciones__icontains=filtros['buscar'])
            | Q(ubicacion__nombre__icontains=filtros['buscar'])
        )

    if filtros.get('categoria'):
        cagadas = cagadas.filter(
            categorizacion=filtros['categoria']
        )

    if filtros.get('visibilidad'):
        cagadas = cagadas.filter(
            visible_para_otros=(filtros['visibilidad'] == 'publicas')
        )

    if filtros.get('favoritas'):
        cagadas = cagadas.filter(
            favorita=True
        )

    # La familia de color se calcula en Python (el color es libre, #RRGGBB)
    if filtros.get('color'):
        ids_color = [
            id_cagada
            for id_cagada, color in cagadas.values_list('id', 'color')
            if familia_color(color) == filtros['color']
        ]

        cagadas = cagadas.filter(
            id__in=ids_color
        )

    filtros_activos = sum(
        1
        for campo in ('buscar', 'categoria', 'color', 'visibilidad', 'favoritas')
        if filtros.get(campo)
    )

    opciones_orden = [
        (valor, texto)
        for valor, (texto, _) in ORDENES_HISTORIAL.items()
    ]

    return render(
        request,
        'cagadas/historial.html',
        {
            'cagadas': cagadas,
            'total_cagadas': todas.count(),
            'orden': orden,
            'opciones_orden': opciones_orden,
            'filtro_form': filtro_form,
            'filtros_activos': filtros_activos,
        }
    )

@login_required
@require_POST
def marcar_favorita(request, id):

    cagada = get_object_or_404(
        Cagada,
        id=id,
        usuario=request.user
    )

    # Alterna la marca (solo guarda ese campo: no recalcula nada más)
    cagada.favorita = not cagada.favorita

    cagada.save(
        update_fields=['favorita']
    )

    # Con JavaScript (favoritas.js): la estrella cambia sin recargar
    if 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({
            'ok': True,
            'favorita': cagada.favorita,
        })

    # Sin JavaScript: volver a la página de origen (con sus filtros) si es de esta web
    destino = request.POST.get('next')

    if destino and url_has_allowed_host_and_scheme(
        url=destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return redirect(destino)

    return redirect('historial_cagadas')


@login_required
def detalle_cagada(request, id):

    cagada = get_object_or_404(
        Cagada.objects.select_related(
            'ubicacion'
        ),
        id=id,
        usuario=request.user
    )

    return render(
        request,
        'cagadas/detalle.html',
        {
            'cagada': cagada
        }
    )

@login_required
def editar_cagada(request, id):

    cagada = get_object_or_404(
        Cagada,
        id=id,
        usuario=request.user
    )

    if request.method == 'POST':

        form = EditarCagadaForm(
            request.POST,
            instance=cagada,
            usuario=request.user
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Los cambios de tu cagada se guardaron.'
            )

            return redirect(
                'detalle_cagada',
                id=cagada.id
            )

    else:

        form = EditarCagadaForm(
            instance=cagada,
            usuario=request.user
        )

    return render(
        request,
        'cagadas/editar.html',
        {
            'form': form,
            'cagada': cagada
        }
    )


@login_required
def eliminar_cagada(request, id):

    cagada = get_object_or_404(
        Cagada,
        id=id,
        usuario=request.user
    )

    if request.method == 'POST':

        cagada.delete()

        messages.success(
            request,
            'La cagada se eliminó de tu historial.'
        )

        return redirect(
            'historial_cagadas'
        )

    return render(
        request,
        'cagadas/eliminar.html',
        {
            'cagada': cagada
        }
    )
