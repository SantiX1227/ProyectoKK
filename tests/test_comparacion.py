"""
Tests de la comparación entre usuarios (analytics_comparacion).

Se ejecutan con:
    python manage.py test tests.test_comparacion    (solo estos)
    python manage.py test                            (todos)

Reglas que vigilan (CLAUDE.md):
- Solo cuentan las cagadas públicas de AMBOS usuarios.
- El marcador da un punto por métrica ganada; el tiempo total no puntúa.
- Del otro usuario solo salen conteos, porcentajes y distancias:
  nunca nombres de lugares ni coordenadas.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.analytics import services
from apps.analytics.views import analytics_comparacion
from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion


# Consultas de una página de comparación (antes del refactor: 18-20)
MAXIMO_CONSULTAS = 20


def crear_usuario(nombre, activo=True):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123',
        is_active=activo
    )


def crear_cagada(usuario, minutos, calificacion=3, visible=True, ubicacion=None):
    """Cagada de `minutos` de duración que terminó hace un rato."""

    final = timezone.now() - timedelta(minutes=10)

    return Cagada.objects.create(
        usuario=usuario,
        ubicacion=ubicacion,
        hora_inicio_cagada=final - timedelta(minutes=minutos),
        hora_final_cagada=final,
        calificacion=calificacion,
        color='#8B4513',
        visible_para_otros=visible,
    )


class ComparacionTests(TestCase):
    """
    Datos del duelo (solo cuentan las públicas):

                     Yo (actual)          Rival (comparado)
    Públicas         3: 5, 10 y 15 min    2: 20 y 30 min
    Calificación     4                    2
    Lugares          ninguno              Bogotá y Medellín (~240 km)
    Privadas         una de 60 min, 0 ★   una de 100 min en «Escondite privado»
    """

    @classmethod
    def setUpTestData(cls):

        cls.yo = crear_usuario('yo')
        cls.rival = crear_usuario('rival')

        cls.casa = Ubicacion.objects.create(
            usuario=cls.rival,
            nombre='Casa secreta del rival',
            tipo='Casa',
            latitud='4.711000',
            longitud='-74.072100',
        )

        cls.finca = Ubicacion.objects.create(
            usuario=cls.rival,
            nombre='Finca del rival',
            tipo='Finca',
            latitud='6.244200',
            longitud='-75.581200',
        )

        cls.escondite = Ubicacion.objects.create(
            usuario=cls.rival,
            nombre='Escondite privado',
            tipo='Otro',
            latitud='10.391000',
            longitud='-75.479400',
        )

        for minutos in (5, 10, 15):
            crear_cagada(cls.yo, minutos, calificacion=4)

        crear_cagada(cls.yo, 60, calificacion=0, visible=False)

        crear_cagada(cls.rival, 20, calificacion=2, ubicacion=cls.casa)
        crear_cagada(cls.rival, 30, calificacion=2, ubicacion=cls.finca)
        crear_cagada(cls.rival, 100, visible=False, ubicacion=cls.escondite)

    def setUp(self):

        self.client.force_login(self.yo)

    def comparar(self, usuario=None):

        return self.client.get(
            reverse(
                'analytics-comparacion',
                args=[(usuario or self.rival).id]
            )
        )

    def metrica(self, respuesta, nombre):

        return next(
            metrica
            for metrica in respuesta.context['metricas_resumen']
            if metrica['nombre'] == nombre
        )

    # ---------------------------------------------------------
    # A quién se puede comparar
    # ---------------------------------------------------------

    def test_compararse_con_uno_mismo_vuelve_a_la_analitica(self):

        self.assertRedirects(
            self.comparar(self.yo),
            reverse('analytics'),
            fetch_redirect_response=False
        )

    def test_un_usuario_que_no_existe_da_404(self):

        respuesta = self.client.get(
            reverse('analytics-comparacion', args=[99999])
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_un_usuario_desactivado_da_404(self):

        desactivado = crear_usuario('desactivado', activo=False)
        crear_cagada(desactivado, 10)

        self.assertEqual(
            self.comparar(desactivado).status_code,
            404
        )

    def test_el_superusuario_no_es_un_rival(self):

        admin = get_user_model().objects.create_superuser(
            username='admin',
            email='admin@example.com',
            password='clave-de-prueba-123'
        )

        self.assertEqual(self.comparar(admin).status_code, 404)

        respuesta = self.client.get(reverse('analytics'))

        self.assertNotIn(admin, respuesta.context['usuarios_comparables'])
        
    def test_la_lista_de_rivales_no_incluye_a_uno_mismo_ni_desactivados(self):

        crear_usuario('desactivado', activo=False)

        respuesta = self.comparar()

        self.assertEqual(
            list(respuesta.context['usuarios_comparables']),
            [self.rival]
        )

    # ---------------------------------------------------------
    # Solo cagadas públicas
    # ---------------------------------------------------------

    def test_solo_cuentan_las_publicas_de_ambos(self):

        respuesta = self.comparar()

        yo = respuesta.context['resumen_actual']
        rival = respuesta.context['resumen_comparado']

        self.assertEqual(yo['total_cagadas'], 3)
        self.assertEqual(yo['duracion_maxima'], timedelta(minutes=15))

        self.assertEqual(rival['total_cagadas'], 2)
        self.assertEqual(rival['duracion_maxima'], timedelta(minutes=30))

    def test_la_ubicacion_privada_no_cuenta(self):

        respuesta = self.comparar()

        self.assertEqual(respuesta.context['ubicaciones_comparado'], 2)
        self.assertEqual(respuesta.context['ubicaciones_actual'], 0)

    # ---------------------------------------------------------
    # Marcador
    # ---------------------------------------------------------

    def test_quien_gana_cada_metrica(self):

        respuesta = self.comparar()

        esperado = {
            'Cagadas públicas': 'actual',
            'Racha más larga': 'empate',
            'Duración promedio': 'comparado',
            'Duración máxima': 'comparado',
            'Calificación promedio': 'actual',
            'Ubicaciones usadas': 'comparado',
            'Mayor distancia entre lugares': 'comparado',
            'Tiempo total': None,
        }

        for nombre, ganador in esperado.items():

            with self.subTest(metrica=nombre):

                self.assertEqual(
                    self.metrica(respuesta, nombre)['ganador'],
                    ganador
                )

    def test_el_tiempo_total_no_puntua(self):

        metrica = self.metrica(self.comparar(), 'Tiempo total')

        self.assertFalse(metrica['puntua'])

    def test_marcador_y_resultado(self):

        respuesta = self.comparar()

        self.assertEqual(respuesta.context['puntos_actual'], 2)
        self.assertEqual(respuesta.context['puntos_comparado'], 4)
        self.assertEqual(respuesta.context['resultado'], 'comparado')

    def test_trotamundos_mide_la_distancia_entre_lugares_publicos(self):

        distancia = self.metrica(
            self.comparar(),
            'Mayor distancia entre lugares'
        )['comparado']

        # Bogotá–Medellín ≈ 240 km (el escondite privado, más lejos, no cuenta)
        self.assertGreater(distancia, 200_000)
        self.assertLess(distancia, 300_000)

    def test_sin_cagadas_publicas_no_hay_datos(self):

        callado = crear_usuario('callado')
        crear_cagada(callado, 10, visible=False)

        respuesta = self.comparar(callado)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['resumen_comparado']['total_cagadas'], 0)
        self.assertEqual(respuesta.context['puntos_comparado'], 0)

    # ---------------------------------------------------------
    # Privacidad geográfica
    # ---------------------------------------------------------

    def test_no_muestra_nombres_de_lugares_del_otro(self):

        respuesta = self.comparar()

        for nombre in (
            'Casa secreta del rival',
            'Finca del rival',
            'Escondite privado',
        ):

            with self.subTest(lugar=nombre):
                self.assertNotContains(respuesta, nombre)

    def test_no_muestra_coordenadas_del_otro(self):

        respuesta = self.comparar()

        for coordenada in ('4.711', '74.072', '6.244', '75.581', '10.391', '75.479'):

            with self.subTest(coordenada=coordenada):
                self.assertNotContains(respuesta, coordenada)
                self.assertNotContains(respuesta, coordenada.replace('.', ','))


class MarcadorTests(TestCase):

    def fila(self, quien):

        return {'ganador': quien}

    def test_gana_quien_suma_mas_puntos(self):

        metricas = [
            self.fila('actual'),
            self.fila('actual'),
            self.fila('comparado'),
            self.fila('empate'),
            self.fila(None),
        ]

        self.assertEqual(services.marcador(metricas), (2, 1, 'actual'))

    def test_empate_y_victoria_del_rival(self):

        self.assertEqual(
            services.marcador([self.fila('actual'), self.fila('comparado')]),
            (1, 1, 'empate')
        )
        self.assertEqual(
            services.marcador([self.fila('comparado')]),
            (0, 1, 'comparado')
        )
        self.assertEqual(services.marcador([]), (0, 0, 'empate'))


class ConsultasComparacionTests(TestCase):

    def test_numero_de_consultas(self):

        yo = crear_usuario('yo_consultas')
        rival = crear_usuario('rival_consultas')

        bogota = Ubicacion.objects.create(
            usuario=rival,
            nombre='Bogotá',
            tipo='Casa',
            latitud='4.711000',
            longitud='-74.072100',
        )

        for minutos in (5, 10, 15):
            crear_cagada(yo, minutos)
            crear_cagada(rival, minutos, ubicacion=bogota)

        peticion = RequestFactory().get('/')
        peticion.user = yo

        with CaptureQueriesContext(connection) as consultas:
            respuesta = analytics_comparacion(peticion, rival.id)

        self.assertEqual(respuesta.status_code, 200)
        self.assertLessEqual(len(consultas), MAXIMO_CONSULTAS)
