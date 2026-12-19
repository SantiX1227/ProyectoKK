"""
Tests de permisos y privacidad: quién puede ver, editar y borrar qué.

Se ejecutan con:
    python manage.py test tests.test_permisos    (solo estos)
    python manage.py test                         (todos)

Reglas que vigilan (CLAUDE.md, «Reglas de negocio»):
- Sin sesión, todas las páginas privadas mandan al login.
- Cada usuario solo ve, edita y borra SUS cagadas y ubicaciones.
- El feed (y sus reacciones) solo usa cagadas públicas.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.models import Cagada
from apps.feed.models import Reaccion
from apps.ubicaciones.models import Ubicacion


CLAVE = 'clave-de-prueba-123'


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password=CLAVE
    )


def crear_cagada(usuario, visible=False, ubicacion=None, observaciones=''):

    inicio = timezone.now() - timedelta(hours=1)

    return Cagada.objects.create(
        usuario=usuario,
        ubicacion=ubicacion,
        hora_inicio_cagada=inicio,
        hora_final_cagada=inicio + timedelta(minutes=5),
        calificacion=3,
        color='#8B4513',
        observaciones=observaciones,
        visible_para_otros=visible,
    )


def crear_ubicacion(usuario, nombre):

    return Ubicacion.objects.create(
        usuario=usuario,
        nombre=nombre,
        tipo='Casa',
        latitud='4.711000',
        longitud='-74.072100',
    )


# =========================================================
# Sin sesión: todo lo privado manda al login
# =========================================================

class SinSesionTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.duena = crear_usuario('duena')
        cls.cagada = crear_cagada(cls.duena, visible=True)
        cls.ubicacion = crear_ubicacion(cls.duena, 'Baño de prueba')

    def urls_privadas(self):

        return [
            reverse('registrar_cagada'),
            reverse('historial_cagadas'),
            reverse('detalle_cagada', args=[self.cagada.id]),
            reverse('editar_cagada', args=[self.cagada.id]),
            reverse('eliminar_cagada', args=[self.cagada.id]),
            reverse('listar_ubicaciones'),
            reverse('crear_ubicacion'),
            reverse('editar_ubicacion', args=[self.ubicacion.id]),
            reverse('eliminar_ubicacion', args=[self.ubicacion.id]),
            reverse('mapa_ubicaciones'),
            reverse('feed_cagadas'),
            reverse('detalle_cagada_publica', args=[self.cagada.id]),
            reverse('analytics'),
            reverse('analytics-comparacion', args=[self.duena.id]),
            reverse('salud'),
            reverse('perfil'),
            reverse('cambiar_contrasena'),
            reverse('eliminar_cuenta'),
        ]

    def test_las_paginas_privadas_mandan_al_login(self):

        for url in self.urls_privadas():

            with self.subTest(url=url):

                respuesta = self.client.get(url)

                self.assertRedirects(
                    respuesta,
                    f"{reverse('login')}?next={url}",
                    fetch_redirect_response=False
                )

    def test_el_inicio_manda_al_login(self):

        self.assertRedirects(
            self.client.get(reverse('home')),
            reverse('login'),
            fetch_redirect_response=False
        )

    def test_sin_sesion_no_se_puede_borrar_nada(self):

        self.client.post(reverse('eliminar_cagada', args=[self.cagada.id]))
        self.client.post(reverse('eliminar_ubicacion', args=[self.ubicacion.id]))

        self.assertTrue(Cagada.objects.filter(id=self.cagada.id).exists())
        self.assertTrue(Ubicacion.objects.filter(id=self.ubicacion.id).exists())


# =========================================================
# Cagadas ajenas: ni verlas, ni editarlas, ni borrarlas
# =========================================================

class CagadasAjenasTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.duena = crear_usuario('duena')
        cls.intrusa = crear_usuario('intrusa')

        # Pública a propósito: aun así, sus páginas privadas son solo de la dueña
        cls.ajena = crear_cagada(cls.duena, visible=True, observaciones='Nota ajena')
        cls.propia = crear_cagada(cls.intrusa)

    def setUp(self):

        self.client.force_login(self.intrusa)

    def test_el_historial_solo_muestra_las_propias(self):

        respuesta = self.client.get(reverse('historial_cagadas'))

        self.assertEqual(
            list(respuesta.context['cagadas']),
            [self.propia]
        )

    def test_las_paginas_de_una_cagada_ajena_dan_404(self):

        for nombre in ('detalle_cagada', 'editar_cagada', 'eliminar_cagada'):

            with self.subTest(vista=nombre):

                respuesta = self.client.get(
                    reverse(nombre, args=[self.ajena.id])
                )

                self.assertEqual(respuesta.status_code, 404)

    def test_no_se_puede_borrar_una_cagada_ajena(self):

        respuesta = self.client.post(
            reverse('eliminar_cagada', args=[self.ajena.id])
        )

        self.assertEqual(respuesta.status_code, 404)
        self.assertTrue(Cagada.objects.filter(id=self.ajena.id).exists())

    def test_no_se_puede_editar_una_cagada_ajena(self):

        respuesta = self.client.post(
            reverse('editar_cagada', args=[self.ajena.id]),
            {
                'calificacion': 0,
                'observaciones': 'Editada por otra persona',
            }
        )

        self.assertEqual(respuesta.status_code, 404)

        self.ajena.refresh_from_db()
        self.assertEqual(self.ajena.observaciones, 'Nota ajena')

    def test_las_propias_si_se_ven(self):

        for nombre in ('detalle_cagada', 'editar_cagada', 'eliminar_cagada'):

            with self.subTest(vista=nombre):

                respuesta = self.client.get(
                    reverse(nombre, args=[self.propia.id])
                )

                self.assertEqual(respuesta.status_code, 200)


# =========================================================
# Ubicaciones ajenas (y el mapa, que muestra coordenadas)
# =========================================================

class UbicacionesAjenasTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.duena = crear_usuario('duena')
        cls.intrusa = crear_usuario('intrusa')

        cls.ajena = crear_ubicacion(cls.duena, 'Baño secreto de la dueña')
        cls.propia = crear_ubicacion(cls.intrusa, 'Mi baño')

        crear_cagada(cls.duena, visible=True, ubicacion=cls.ajena)

    def setUp(self):

        self.client.force_login(self.intrusa)

    def test_la_lista_solo_muestra_las_propias(self):

        respuesta = self.client.get(reverse('listar_ubicaciones'))

        self.assertEqual(
            list(respuesta.context['ubicaciones']),
            [self.propia]
        )

    def test_editar_o_borrar_una_ubicacion_ajena_da_404(self):

        for nombre in ('editar_ubicacion', 'eliminar_ubicacion'):

            with self.subTest(vista=nombre):

                respuesta = self.client.get(
                    reverse(nombre, args=[self.ajena.id])
                )

                self.assertEqual(respuesta.status_code, 404)

    def test_no_se_puede_borrar_una_ubicacion_ajena(self):

        self.client.post(reverse('eliminar_ubicacion', args=[self.ajena.id]))

        self.assertTrue(Ubicacion.objects.filter(id=self.ajena.id).exists())

    def test_el_mapa_no_muestra_lugares_ajenos(self):

        respuesta = self.client.get(reverse('mapa_ubicaciones'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'Baño secreto de la dueña')
        self.assertContains(respuesta, 'Mi baño')


# =========================================================
# Feed: solo cagadas públicas (también al reaccionar)
# =========================================================

class FeedPrivacidadTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.autora = crear_usuario('autora')
        cls.lectora = crear_usuario('lectora')

        cls.publica = crear_cagada(cls.autora, visible=True)
        cls.privada = crear_cagada(cls.autora, visible=False)

    def setUp(self):

        self.client.force_login(self.lectora)

    def url_reaccion(self, cagada, tipo='GG'):

        return reverse(
            'reaccionar_cagada',
            args=[cagada.id, tipo]
        )

    def test_el_feed_solo_muestra_publicas(self):

        respuesta = self.client.get(reverse('feed_cagadas'))

        self.assertEqual(
            list(respuesta.context['page_obj'].object_list),
            [self.publica]
        )

    def test_el_detalle_publico_de_una_privada_da_404(self):

        privada = self.client.get(
            reverse('detalle_cagada_publica', args=[self.privada.id])
        )
        publica = self.client.get(
            reverse('detalle_cagada_publica', args=[self.publica.id])
        )

        self.assertEqual(privada.status_code, 404)
        self.assertEqual(publica.status_code, 200)

    def test_no_se_puede_reaccionar_a_una_privada(self):

        respuesta = self.client.post(self.url_reaccion(self.privada))

        self.assertEqual(respuesta.status_code, 404)
        self.assertFalse(Reaccion.objects.exists())

    def test_reaccionar_solo_con_post_y_tipo_valido(self):

        self.client.get(self.url_reaccion(self.publica))
        self.client.post(self.url_reaccion(self.publica, tipo='INVENTADO'))

        self.assertFalse(Reaccion.objects.exists())

    def test_reaccionar_dos_veces_igual_la_quita(self):

        self.client.post(self.url_reaccion(self.publica))
        self.assertEqual(Reaccion.objects.count(), 1)

        self.client.post(self.url_reaccion(self.publica))
        self.assertEqual(Reaccion.objects.count(), 0)

    def test_tras_reaccionar_no_redirige_a_otro_sitio(self):

        respuesta = self.client.post(
            self.url_reaccion(self.publica),
            HTTP_REFERER='https://sitio-malicioso.example/robo'
        )

        self.assertRedirects(
            respuesta,
            reverse('feed_cagadas'),
            fetch_redirect_response=False
        )
