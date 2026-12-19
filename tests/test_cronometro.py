"""
Tests del cronómetro con las horas del servidor (cagadas/cronometro.py y
las vistas cronometro_iniciar / terminar / reiniciar).

Se ejecutan con:
    python manage.py test tests.test_cronometro    (solo estos)
    python manage.py test                           (todos)

Lo que vigilan:
- Las horas las pone el reloj del servidor, nunca el cliente.
- Un doble toque no reinicia ni mueve las horas.
- Sin sesión → login; por GET → 405.
- Con JavaScript responde JSON; sin JavaScript guarda el borrador y vuelve.
- Un valor roto en la sesión cuenta como «sin iniciar».
"""

from datetime import datetime, timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas import cronometro


CLAVE = 'clave-de-prueba-123'

JSON = {'HTTP_ACCEPT': 'application/json'}

URLS = (
    'cronometro_iniciar',
    'cronometro_terminar',
    'cronometro_reiniciar',
)


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password=CLAVE
    )


# =========================================================
# cronometro.py (con una sesión de mentira: un dict)
# =========================================================

class CronometroTests(SimpleTestCase):

    def setUp(self):

        self.sesion = {}
        self.ahora = datetime(2026, 12, 15, 13, 0, tzinfo=dt_timezone.utc)

    def test_sin_iniciar(self):

        self.assertEqual(
            cronometro.leer(self.sesion),
            {'inicio': None, 'final': None}
        )

    def test_iniciar_y_terminar(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.terminar(self.sesion, self.ahora + timedelta(minutes=5))

        estado = cronometro.leer(self.sesion)

        self.assertEqual(estado['inicio'], self.ahora)
        self.assertEqual(estado['final'], self.ahora + timedelta(minutes=5))

    def test_iniciar_dos_veces_no_mueve_el_inicio(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.iniciar(self.sesion, self.ahora + timedelta(minutes=3))

        self.assertEqual(cronometro.leer(self.sesion)['inicio'], self.ahora)

    def test_iniciar_con_una_terminada_no_la_toca(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.terminar(self.sesion, self.ahora + timedelta(minutes=5))
        cronometro.iniciar(self.sesion, self.ahora + timedelta(minutes=9))

        estado = cronometro.leer(self.sesion)

        self.assertEqual(estado['inicio'], self.ahora)
        self.assertEqual(estado['final'], self.ahora + timedelta(minutes=5))

    def test_terminar_sin_iniciar_da_none(self):

        self.assertIsNone(cronometro.terminar(self.sesion, self.ahora))
        self.assertNotIn(cronometro.CLAVE_SESION, self.sesion)

    def test_terminar_dos_veces_se_queda_con_el_primer_final(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.terminar(self.sesion, self.ahora + timedelta(minutes=5))
        cronometro.terminar(self.sesion, self.ahora + timedelta(minutes=8))

        self.assertEqual(
            cronometro.leer(self.sesion)['final'],
            self.ahora + timedelta(minutes=5)
        )

    def test_terminar_en_el_mismo_instante_no_termina(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.terminar(self.sesion, self.ahora)

        self.assertIsNone(cronometro.leer(self.sesion)['final'])

    def test_reiniciar_borra(self):

        cronometro.iniciar(self.sesion, self.ahora)
        cronometro.reiniciar(self.sesion)

        self.assertEqual(cronometro.leer(self.sesion)['inicio'], None)
        self.assertNotIn(cronometro.CLAVE_SESION, self.sesion)

    def test_valores_rotos_cuentan_como_sin_iniciar_y_se_borran(self):

        rotos = [
            'texto',
            {'inicio': 'no-es-fecha', 'final': None},
            {'inicio': '2026-12-15T13:00:00', 'final': None},
            {'inicio': self.ahora.isoformat(), 'final': 'roto'},
            {
                'inicio': self.ahora.isoformat(),
                'final': (self.ahora - timedelta(minutes=1)).isoformat(),
            },
        ]

        for valor in rotos:

            with self.subTest(valor=valor):

                self.sesion[cronometro.CLAVE_SESION] = valor

                self.assertEqual(
                    cronometro.leer(self.sesion),
                    {'inicio': None, 'final': None}
                )
                self.assertNotIn(cronometro.CLAVE_SESION, self.sesion)

    def test_a_json(self):

        cronometro.iniciar(self.sesion, self.ahora)

        self.assertEqual(
            cronometro.a_json(cronometro.leer(self.sesion), self.ahora),
            {
                'inicio': '2026-12-15T13:00:00+00:00',
                'final': None,
                'ahora': '2026-12-15T13:00:00+00:00',
            }
        )


# =========================================================
# Vistas
# =========================================================

class VistasCronometroTests(TestCase):

    def setUp(self):

        self.usuaria = crear_usuario('ana')
        self.client.force_login(self.usuaria)

    def post(self, nombre, datos=None, json=True):

        return self.client.post(
            reverse(nombre),
            datos or {},
            **(JSON if json else {})
        )

    def estado(self):

        return cronometro.leer(self.client.session)

    def test_sin_sesion_mandan_al_login(self):

        self.client.logout()

        for nombre in URLS:

            with self.subTest(url=nombre):

                url = reverse(nombre)

                self.assertRedirects(
                    self.client.post(url),
                    f"{reverse('login')}?next={url}",
                    fetch_redirect_response=False
                )

    def test_solo_aceptan_post(self):

        for nombre in URLS:

            with self.subTest(url=nombre):
                self.assertEqual(self.client.get(reverse(nombre)).status_code, 405)

    def test_iniciar_usa_la_hora_del_servidor(self):

        # Se guarda redondeada al segundo
        antes = timezone.now().replace(microsecond=0)

        respuesta = self.post('cronometro_iniciar', {
            # Lo que mande el cliente se ignora
            'hora_inicio_cagada': '2020-01-01T00:00:00-05:00',
        })

        despues = timezone.now()

        datos = respuesta.json()
        inicio = self.estado()['inicio']

        self.assertTrue(datos['ok'])
        self.assertTrue(antes <= inicio <= despues)
        self.assertEqual(inicio.microsecond, 0)
        self.assertEqual(datos['inicio'], inicio.isoformat())
        self.assertIsNone(datos['final'])
        self.assertIsNotNone(datos['ahora'])

    def empezar_hace(self, segundos):
        """Cronómetro iniciado hace unos segundos (las horas van al segundo)."""

        sesion = self.client.session

        cronometro.iniciar(
            sesion,
            timezone.now().replace(microsecond=0) - timedelta(seconds=segundos)
        )

        sesion.save()

    def test_terminar(self):

        self.empezar_hace(5)

        datos = self.post('cronometro_terminar').json()

        estado = self.estado()

        self.assertTrue(datos['ok'])
        self.assertIsNotNone(estado['final'])
        self.assertGreater(estado['final'], estado['inicio'])
        self.assertEqual(estado['final'].microsecond, 0)
        self.assertEqual(datos['final'], estado['final'].isoformat())

    def test_terminar_en_el_mismo_segundo_sigue_en_progreso(self):

        self.post('cronometro_iniciar')

        sesion = self.client.session
        inicio = cronometro.leer(sesion)['inicio']

        # Se fuerza el mismo segundo del inicio
        cronometro.terminar(sesion, inicio)
        sesion.save()

        self.assertIsNone(self.estado()['final'])

    def test_terminar_sin_iniciar_da_error(self):

        respuesta = self.post('cronometro_terminar')

        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(
            respuesta.json(),
            {'ok': False, 'error': 'Primero inicia la cagada.'}
        )

    def test_terminar_sin_iniciar_y_sin_javascript_avisa(self):

        respuesta = self.post('cronometro_terminar', json=False)

        self.assertRedirects(
            respuesta,
            reverse('registrar_cagada'),
            fetch_redirect_response=False
        )

        self.assertContains(
            self.client.get(reverse('registrar_cagada')),
            'Primero inicia la cagada.'
        )

    def test_reiniciar(self):

        self.post('cronometro_iniciar')

        datos = self.post('cronometro_reiniciar').json()

        self.assertTrue(datos['ok'])
        self.assertIsNone(datos['inicio'])
        self.assertIsNone(self.estado()['inicio'])

    def test_sin_javascript_guarda_el_borrador_y_vuelve(self):

        respuesta = self.post(
            'cronometro_iniciar',
            {'calificacion': '4', 'observaciones': 'Con calma'},
            json=False
        )

        self.assertRedirects(
            respuesta,
            reverse('registrar_cagada'),
            fetch_redirect_response=False
        )

        borrador = self.client.session['cagada_borrador']

        self.assertEqual(borrador['observaciones'], 'Con calma')
        self.assertNotIn('csrfmiddlewaretoken', borrador)
        self.assertIsNotNone(self.estado()['inicio'])

    def test_cada_sesion_tiene_su_cronometro(self):

        self.post('cronometro_iniciar')

        otro = self.client_class()
        otro.force_login(crear_usuario('otra'))

        self.assertNotIn(cronometro.CLAVE_SESION, otro.session)

    def test_cerrar_sesion_borra_el_cronometro(self):

        self.post('cronometro_iniciar')

        self.client.post(reverse('logout'))
        self.client.force_login(self.usuaria)

        self.assertIsNone(self.estado()['inicio'])
