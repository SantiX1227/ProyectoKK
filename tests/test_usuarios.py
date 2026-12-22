"""
Tests de cuentas de usuario: login por correo, cierre de sesión, registro,
perfil, cambio y recuperación de contraseña y eliminación de la cuenta.

Se ejecutan con:
    python manage.py test tests.test_usuarios    (solo estos)
    python manage.py test                         (todos)
"""

import shutil
import tempfile
from datetime import timedelta
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion
from PIL import Image


CLAVE = 'clave-de-prueba-123'
CLAVE_NUEVA = 'otra-clave-segura-456'
CODIGO = 'codigo-de-prueba'

Usuario = get_user_model()


def crear_usuario(nombre, activo=True):

    return Usuario.objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password=CLAVE,
        is_active=activo
    )


def sesion_iniciada(cliente):
    """True si el cliente tiene una sesión con usuario."""

    return '_auth_user_id' in cliente.session


# =========================================================
# Iniciar sesión (con el correo)
# =========================================================

class LoginTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')

    def entrar(self, email='usuaria@example.com', password=CLAVE, siguiente=None):

        url = reverse('login')

        if siguiente:
            url = f'{url}?next={siguiente}'

        return self.client.post(
            url,
            {
                'email': email,
                'password': password,
            }
        )

    def test_entra_con_el_correo_y_va_al_inicio(self):

        respuesta = self.entrar()

        self.assertRedirects(respuesta, reverse('home'), fetch_redirect_response=False)
        self.assertTrue(sesion_iniciada(self.client))

    def test_el_correo_no_distingue_mayusculas(self):

        self.entrar(email='USUARIA@Example.com')

        self.assertTrue(sesion_iniciada(self.client))

    def test_contrasena_incorrecta(self):

        respuesta = self.entrar(password='no-es-esta')

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'El correo o la contraseña son incorrectos.')
        self.assertFalse(sesion_iniciada(self.client))

    def test_correo_que_no_existe(self):

        respuesta = self.entrar(email='nadie@example.com')

        self.assertContains(respuesta, 'El correo o la contraseña son incorrectos.')
        self.assertFalse(sesion_iniciada(self.client))

    def test_un_usuario_desactivado_no_entra(self):

        crear_usuario('bloqueada', activo=False)

        self.entrar(email='bloqueada@example.com')

        self.assertFalse(sesion_iniciada(self.client))

    def test_con_sesion_iniciada_el_login_manda_al_inicio(self):

        self.client.force_login(self.usuaria)

        self.assertRedirects(
            self.client.get(reverse('login')),
            reverse('home'),
            fetch_redirect_response=False
        )

    def test_vuelve_a_la_pagina_que_se_queria_abrir(self):

        historial = reverse('historial_cagadas')

        respuesta = self.entrar(siguiente=historial)

        self.assertRedirects(respuesta, historial, fetch_redirect_response=False)

    def test_no_redirige_a_otro_sitio(self):

        respuesta = self.entrar(siguiente='https://sitio-malicioso.example/')

        self.assertRedirects(respuesta, reverse('home'), fetch_redirect_response=False)

    def test_sin_javascript_el_correo_se_queda_escrito(self):

        respuesta = self.entrar(password='no-es-esta')

        self.assertContains(respuesta, 'value="usuaria@example.com"')


# =========================================================
# Login sin recargar (usuarios.js lo envía con fetch y pide JSON)
# =========================================================

class LoginSinRecargarTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')

    def entrar(self, password=CLAVE, siguiente=None):

        url = reverse('login')

        if siguiente:
            url = f'{url}?next={siguiente}'

        return self.client.post(
            url,
            {
                'email': 'usuaria@example.com',
                'password': password,
            },
            HTTP_ACCEPT='application/json'
        )

    def test_error_en_json_sin_iniciar_sesion(self):

        respuesta = self.entrar(password='no-es-esta')

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json(),
            {
                'ok': False,
                'error': 'El correo o la contraseña son incorrectos.',
            }
        )
        self.assertFalse(sesion_iniciada(self.client))

    def test_correcto_inicia_sesion_y_dice_adonde_ir(self):

        respuesta = self.entrar()

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.json(),
            {
                'ok': True,
                'redirect': reverse('home'),
            }
        )
        self.assertTrue(sesion_iniciada(self.client))

    def test_respeta_next(self):

        historial = reverse('historial_cagadas')

        respuesta = self.entrar(siguiente=historial)

        self.assertEqual(respuesta.json()['redirect'], historial)

    def test_next_de_otro_sitio_va_al_inicio(self):

        respuesta = self.entrar(siguiente='https://sitio-malicioso.example/')

        self.assertEqual(respuesta.json()['redirect'], reverse('home'))


# =========================================================
# Cerrar sesión
# =========================================================

class LogoutTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')

    def setUp(self):

        self.client.force_login(self.usuaria)

    def test_cerrar_sesion_con_el_boton(self):

        respuesta = self.client.post(reverse('logout'))

        self.assertRedirects(respuesta, reverse('login'), fetch_redirect_response=False)
        self.assertFalse(sesion_iniciada(self.client))

    def test_un_enlace_no_cierra_la_sesion(self):

        # Con GET, cualquier web podría cerrarte la sesión con un enlace o una imagen
        self.client.get(reverse('logout'))

        self.assertTrue(sesion_iniciada(self.client))


# =========================================================
# Registro
# =========================================================
@override_settings(CODIGO_INVITACION=CODIGO)
class RegistroTests(TestCase):

    def datos(self, **cambios):

        datos = {
            'username': 'nueva',
            'email': 'nueva@example.com',
            'first_name': 'Nueva',
            'last_name': 'Usuaria',
            'fecha_nacimiento': '2000-01-15',
            'password1': CLAVE_NUEVA,
            'password2': CLAVE_NUEVA,
            'codigo_invitacion': CODIGO,
        }

        datos.update(cambios)

        return datos

    def registrarse(self, **cambios):

        return self.client.post(
            reverse('registro'),
            self.datos(**cambios)
        )

    def test_crea_la_cuenta_y_entra(self):

        respuesta = self.registrarse()

        self.assertRedirects(respuesta, reverse('home'), fetch_redirect_response=False)
        self.assertTrue(Usuario.objects.filter(email='nueva@example.com').exists())
        self.assertTrue(sesion_iniciada(self.client))

    def test_sin_el_codigo_correcto_no_se_crea_la_cuenta(self):

        for codigo in ('', 'otro-codigo'):

            with self.subTest(codigo=codigo):

                respuesta = self.registrarse(codigo_invitacion=codigo)

                self.assertIn('codigo_invitacion', respuesta.context['form'].errors)
                self.assertFalse(Usuario.objects.exists())
                self.assertFalse(sesion_iniciada(self.client))

    def test_el_codigo_no_distingue_mayusculas_ni_espacios(self):

        self.registrarse(codigo_invitacion=f' {CODIGO.capitalize()} ')

        self.assertTrue(Usuario.objects.exists())

    @override_settings(CODIGO_INVITACION='')
    def test_si_falta_el_codigo_en_la_configuracion_nadie_se_registra(self):

        for codigo in ('', ' ', CODIGO):

            with self.subTest(codigo=codigo):

                self.registrarse(codigo_invitacion=codigo)

                self.assertFalse(Usuario.objects.exists())

    def test_correo_repetido(self):

        crear_usuario('nueva')

        respuesta = self.registrarse(username='otra')

        self.assertIn('email', respuesta.context['form'].errors)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_correo_repetido_con_otras_mayusculas(self):

        # Si se aceptara, el login por correo (email__iexact) encontraría dos cuentas
        crear_usuario('nueva')

        respuesta = self.registrarse(username='otra', email='NUEVA@example.com')

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('email', respuesta.context['form'].errors)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_las_contrasenas_no_coinciden(self):

        respuesta = self.registrarse(password2='otra-cosa-789')

        self.assertIn('password2', respuesta.context['form'].errors)
        self.assertFalse(Usuario.objects.exists())

    def test_fecha_de_nacimiento_en_el_futuro(self):

        manana = timezone.localdate() + timedelta(days=1)

        respuesta = self.registrarse(fecha_nacimiento=manana.isoformat())

        self.assertIn('fecha_nacimiento', respuesta.context['form'].errors)
        self.assertFalse(Usuario.objects.exists())


# =========================================================
# Perfil
# =========================================================

class PerfilTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')
        cls.otra = crear_usuario('otra')

    def setUp(self):

        self.client.force_login(self.usuaria)

    def guardar(self, **cambios):

        datos = {
            'username': 'usuaria',
            'email': 'usuaria@example.com',
            'first_name': 'Ana',
            'last_name': 'Pérez',
            'fecha_nacimiento': '1995-06-20',
        }

        datos.update(cambios)

        return self.client.post(reverse('perfil'), datos)

    def test_actualiza_los_datos(self):

        respuesta = self.guardar()

        self.assertRedirects(respuesta, reverse('perfil'), fetch_redirect_response=False)

        self.usuaria.refresh_from_db()
        self.assertEqual(self.usuaria.first_name, 'Ana')

    def test_no_puede_quedarse_con_el_correo_de_otra(self):

        for email in ('otra@example.com', 'OTRA@example.com'):

            with self.subTest(email=email):

                respuesta = self.guardar(email=email)

                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('email', respuesta.context['form'].errors)

        self.usuaria.refresh_from_db()
        self.assertEqual(self.usuaria.email, 'usuaria@example.com')

    def test_fecha_de_nacimiento_en_el_futuro(self):

        manana = timezone.localdate() + timedelta(days=1)

        respuesta = self.guardar(fecha_nacimiento=manana.isoformat())

        self.assertIn('fecha_nacimiento', respuesta.context['form'].errors)


# =========================================================
# Contraseña: cambiarla y recuperarla
# =========================================================

class ContrasenaTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')

    def cambiar(self, actual=CLAVE):

        return self.client.post(
            reverse('cambiar_contrasena'),
            {
                'old_password': actual,
                'new_password1': CLAVE_NUEVA,
                'new_password2': CLAVE_NUEVA,
            }
        )

    def test_cambiarla_no_cierra_la_sesion(self):

        self.client.force_login(self.usuaria)

        respuesta = self.cambiar()

        self.assertRedirects(respuesta, reverse('perfil'), fetch_redirect_response=False)

        # Sigue dentro: el perfil carga sin mandar al login
        self.assertEqual(self.client.get(reverse('perfil')).status_code, 200)

        self.usuaria.refresh_from_db()
        self.assertTrue(self.usuaria.check_password(CLAVE_NUEVA))

    def test_con_la_contrasena_actual_incorrecta_no_cambia(self):

        self.client.force_login(self.usuaria)

        respuesta = self.cambiar(actual='no-es-esta')

        self.assertIn('old_password', respuesta.context['form'].errors)

        self.usuaria.refresh_from_db()
        self.assertTrue(self.usuaria.check_password(CLAVE))

    def test_si_se_olvida_se_le_pide_al_amo(self):

        respuesta = self.client.get(reverse('password_reset'))

        self.assertTemplateUsed(respuesta, 'usuarios/password_reset.html')
        self.assertContains(respuesta, reverse('login'))

    def test_la_pagina_de_olvidada_no_envia_correos(self):

        respuesta = self.client.post(
            reverse('password_reset'),
            {'email': 'usuaria@example.com'}
        )

        self.assertEqual(respuesta.status_code, 405)
        self.assertEqual(len(mail.outbox), 0)

# =========================================================
# Registro y perfil sin recargar (usuarios.js los envía con fetch)
# =========================================================

def foto_de_prueba():
    """Un PNG pequeño de verdad (ImageField lo valida con Pillow)."""

    imagen = BytesIO()
    Image.new('RGB', (10, 10), '#8B4513').save(imagen, 'PNG')

    return SimpleUploadedFile(
        'foto.png',
        imagen.getvalue(),
        content_type='image/png'
    )


# Las fotos de estos tests van a una carpeta temporal, no a media/
MEDIA_TEMPORAL = tempfile.mkdtemp()

@override_settings(CODIGO_INVITACION=CODIGO)
@override_settings(
    MEDIA_ROOT=MEDIA_TEMPORAL,
    # Aunque .env tenga CLOUDINARY_URL, los tests no suben nada
    STORAGES={
        'default': {
            'BACKEND': 'django.core.files.storage.FileSystemStorage',
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }
)
class RegistroYPerfilSinRecargarTests(TestCase):

    @classmethod
    def tearDownClass(cls):

        super().tearDownClass()
        shutil.rmtree(MEDIA_TEMPORAL, ignore_errors=True)

    def registrarse(self, **cambios):

        datos = {
            'username': 'nueva',
            'email': 'nueva@example.com',
            'password1': CLAVE_NUEVA,
            'password2': CLAVE_NUEVA,
            'foto': foto_de_prueba(),
            'codigo_invitacion': CODIGO,
        }

        datos.update(cambios)

        return self.client.post(
            reverse('registro'),
            datos,
            HTTP_ACCEPT='application/json'
        )

    def test_registro_con_errores_responde_cada_campo(self):

        crear_usuario('nueva')

        respuesta = self.registrarse(
            username='otra',
            password2='no-coincide-789'
        )

        self.assertEqual(respuesta.status_code, 400)

        errores = respuesta.json()['errores']

        self.assertIn('email', errores)
        self.assertIn('password2', errores)
        self.assertNotIn('codigo_invitacion', errores)
        self.assertEqual(Usuario.objects.count(), 1)

    def test_registro_correcto_con_foto(self):

        respuesta = self.registrarse()

        self.assertEqual(
            respuesta.json(),
            {
                'ok': True,
                'redirect': reverse('home'),
            }
        )
        self.assertTrue(sesion_iniciada(self.client))

        nueva = Usuario.objects.get(email='nueva@example.com')
        self.assertTrue(nueva.foto.name.endswith('.png'))

        # El aviso de bienvenida espera en la página a la que se va
        inicio = self.client.get(reverse('home'))
        self.assertContains(inicio, 'Te damos la bienvenida')

    def test_perfil_con_errores_no_guarda(self):

        usuaria = crear_usuario('usuaria')
        crear_usuario('otra')
        self.client.force_login(usuaria)

        respuesta = self.client.post(
            reverse('perfil'),
            {
                'username': 'usuaria',
                'email': 'OTRA@example.com',
            },
            HTTP_ACCEPT='application/json'
        )

        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('email', respuesta.json()['errores'])

        usuaria.refresh_from_db()
        self.assertEqual(usuaria.email, 'usuaria@example.com')

    def test_perfil_correcto_con_foto(self):

        usuaria = crear_usuario('usuaria')
        self.client.force_login(usuaria)

        respuesta = self.client.post(
            reverse('perfil'),
            {
                'username': 'usuaria',
                'email': 'usuaria@example.com',
                'first_name': 'Ana',
                'foto': foto_de_prueba(),
            },
            HTTP_ACCEPT='application/json'
        )

        self.assertEqual(
            respuesta.json(),
            {
                'ok': True,
                'redirect': reverse('perfil'),
            }
        )

        usuaria.refresh_from_db()
        self.assertEqual(usuaria.first_name, 'Ana')
        self.assertTrue(usuaria.foto)


# =========================================================
# Eliminar la cuenta
# =========================================================

class EliminarCuentaTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')

        ubicacion = Ubicacion.objects.create(
            usuario=cls.usuaria,
            nombre='Mi baño',
            tipo='Casa',
        )

        inicio = timezone.now() - timedelta(hours=1)

        Cagada.objects.create(
            usuario=cls.usuaria,
            ubicacion=ubicacion,
            hora_inicio_cagada=inicio,
            hora_final_cagada=inicio + timedelta(minutes=5),
            calificacion=3,
            color='#8B4513',
        )

    def setUp(self):

        self.client.force_login(self.usuaria)

    def eliminar(self, password=CLAVE):

        return self.client.post(
            reverse('eliminar_cuenta'),
            {'password': password}
        )

    def test_abrir_la_pagina_no_borra_nada(self):

        self.client.get(reverse('eliminar_cuenta'))

        self.assertTrue(Usuario.objects.filter(id=self.usuaria.id).exists())

    def test_con_la_contrasena_incorrecta_no_se_borra(self):

        respuesta = self.eliminar(password='no-es-esta')

        self.assertContains(respuesta, 'La contraseña es incorrecta.')
        self.assertTrue(Usuario.objects.filter(id=self.usuaria.id).exists())

    def test_borra_la_cuenta_y_todos_sus_datos(self):

        respuesta = self.eliminar()

        self.assertRedirects(respuesta, reverse('registro'), fetch_redirect_response=False)
        self.assertFalse(sesion_iniciada(self.client))

        self.assertFalse(Usuario.objects.filter(id=self.usuaria.id).exists())
        self.assertFalse(Cagada.objects.exists())
        self.assertFalse(Ubicacion.objects.exists())
