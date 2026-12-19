from django.contrib.auth import (
    authenticate,
    login,
    logout,
    update_session_auth_hash
)
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.contrib import messages

from .forms import RegistroUsuarioForm, PerfilUsuarioForm


ERROR_LOGIN = 'El correo o la contraseña son incorrectos.'


def _quiere_json(request):
    """
    True si el formulario se envió con JavaScript (fetch) y espera JSON
    en lugar de una página: así se muestran los errores sin recargar.
    """

    return 'application/json' in request.headers.get('Accept', '')


def _errores_json(form):
    """
    Errores del formulario para mostrarlos sin recargar:
    {campo: [mensajes]}; '__all__' son los errores generales.
    """

    errores = {
        campo: [
            error['message']
            for error in lista
        ]
        for campo, lista in form.errors.get_json_data().items()
    }

    return JsonResponse(
        {
            'ok': False,
            'errores': errores,
        },
        status=400
    )


def _destino_tras_login(request):
    """
    La página que se quería abrir (?next=) si es de esta web;
    si no, el inicio.
    """

    siguiente = request.GET.get('next')

    if siguiente and url_has_allowed_host_and_scheme(
        siguiente,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure()
    ):
        return siguiente

    return reverse('home')


def iniciar_sesion(request):

    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':

        email = request.POST.get('email')
        password = request.POST.get('password')

        usuario = authenticate(
            request,
            email=email,
            password=password
        )

        if usuario is not None:

            login(request, usuario)

            destino = _destino_tras_login(request)

            if _quiere_json(request):
                return JsonResponse({
                    'ok': True,
                    'redirect': destino,
                })

            return redirect(destino)

        if _quiere_json(request):
            return JsonResponse(
                {
                    'ok': False,
                    'error': ERROR_LOGIN,
                },
                status=400
            )

        # Sin JavaScript: se recarga, pero el correo se queda escrito
        return render(
            request,
            'usuarios/login.html',
            {
                'error': ERROR_LOGIN,
                'email': email,
            }
        )

    return render(request, 'usuarios/login.html')

@login_required
@require_POST
def cerrar_sesion(request):

    logout(request)

    return redirect('login')


def registrarse(request):

    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':

        form = RegistroUsuarioForm(request.POST, request.FILES)

        if form.is_valid():

            usuario = form.save()

            login(request, usuario)

            messages.success(
                request,
                f'Te damos la bienvenida al Proyecto KK, {usuario.username}. '
                'Ya puedes registrar tu primera cagada.'
            )

            if _quiere_json(request):
                return JsonResponse({
                    'ok': True,
                    'redirect': reverse('home'),
                })

            return redirect('home')

        # Con JavaScript, los errores se muestran sin recargar (y la foto
        # elegida no se pierde)
        if _quiere_json(request):
            return _errores_json(form)

    else:

        form = RegistroUsuarioForm()

    return render(
        request,
        'usuarios/register.html',
        {
            'form': form
        }
    )

@login_required
def perfil(request):

    if request.method == 'POST':

        form = PerfilUsuarioForm(
            request.POST,
            request.FILES,
            instance=request.user
        )

        if form.is_valid():

            form.save()

            messages.success(
                request,
                'Tu perfil de mierda se actualizó.'
            )

            if _quiere_json(request):
                return JsonResponse({
                    'ok': True,
                    'redirect': reverse('perfil'),
                })

            return redirect('perfil')

        if _quiere_json(request):
            return _errores_json(form)

    else:

        form = PerfilUsuarioForm(
            instance=request.user
        )

    return render(
        request,
        'usuarios/perfil.html',
        {
            'form': form
        }
    )

@login_required
def cambiar_contrasena(request):

    if request.method == 'POST':

        form = PasswordChangeForm(
            request.user,
            request.POST
        )

        if form.is_valid():

            usuario = form.save()

            update_session_auth_hash(
                request,
                usuario
            )

            messages.success(
                request,
                'Tu contraseña de mierda se cambió. Tu sesión sigue abierta.'
            )

            return redirect('perfil')
        
    else:

        form = PasswordChangeForm(
            request.user
        )

    return render(
        request,
        'usuarios/cambiar_contrasena.html',
        {
            'form': form
        }
    )

@login_required
def eliminar_cuenta(request):

    
    if request.method == 'POST':

        password = request.POST.get('password')

        if request.user.check_password(password):

            usuario = request.user

            logout(request)

            usuario.delete()

            messages.info(
                request,
                'Sos una mierda, Tu cuenta y todos tus datos se eliminaron. '
                'Si quieres volver, puedes crear una cuenta nueva.'
            )

            return redirect('registro')

        return render(
            request,
            'usuarios/eliminar_cuenta.html',
            {
                'error': 'La contraseña es incorrecta.'
            }
        )

    return render(
        request,
        'usuarios/eliminar_cuenta.html'
    )
