"""
Tests de la analítica personal (vista `analytics`).

Se ejecutan con:
    python manage.py test tests.test_analytics    (solo estos)
    python manage.py test                          (todos)

Fijan los números que recibe analytics.html (fases A, B, C y D) con datos
conocidos, para que el paso de la lógica a services.py no cambie ninguno.
La racha y «Tu año» tienen sus propios tests (test_rachas, test_anual).

Reglas que vigilan:
- Cuenta todas las cagadas del usuario (públicas y privadas), nunca las ajenas.
- Días, horas y meses según la hora local de Bogotá.
- Con un usuario sin cagadas no hay errores y los extremos son None.
- Empates en los extremos: gana la primera categoría (por número) y el lugar
  que va antes en la lista (más cagadas; si no, por nombre).
- La vista no vuelve a hacer una consulta por cada extremo (MAXIMO_CONSULTAS).
"""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.analytics import services
from apps.analytics.views import analytics
from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion


BOGOTA = ZoneInfo('America/Bogota')

# 10 de la analítica (con la evolución y los insights) + racha, «Tu año» y la lista de rivales (antes del refactor: 28)
MAXIMO_CONSULTAS = 16


def crear_usuario(nombre, activo=True):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123',
        is_active=activo
    )


def crear_ubicacion(usuario, nombre, latitud, longitud):

    return Ubicacion.objects.create(
        usuario=usuario,
        nombre=nombre,
        tipo='Casa',
        latitud=latitud,
        longitud=longitud,
    )


def crear_cagada(
    usuario,
    inicio,
    minutos,
    calificacion,
    categoria,
    ubicacion=None,
    visible=False
):
    """`inicio` es una tupla (año, mes, día, hora, minuto) en hora de Bogotá."""

    hora_inicio = datetime(*inicio, tzinfo=BOGOTA)

    return Cagada.objects.create(
        usuario=usuario,
        ubicacion=ubicacion,
        hora_inicio_cagada=hora_inicio,
        hora_final_cagada=hora_inicio + timedelta(minutes=minutos),
        calificacion=calificacion,
        categorizacion=categoria,
        color='#8B4513',
        visible_para_otros=visible,
    )


def minutos(cantidad):

    return timedelta(minutes=cantidad)


class AnaliticaPersonalTests(TestCase):
    """
    Datos (hora de Bogotá), sin empates en ningún extremo:

    Cagada  Fecha                  Duración  Nota  Categoría     Lugar
    c1      lun 2026-11-02 07:00   10 min    4     1 Normal      Casa
    c2      lun 2026-11-09 07:30    6 min    3     1 Normal      Casa
    c3      mié 2026-11-04 15:00   20 min    5     3 Larga       Oficina
    c4      vie 2026-12-04 22:00    3 min    1     2 Rápida      —

    Más una cagada de otro usuario que nunca debe contar.
    """

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('analista')
        cls.otro = crear_usuario('rival')
        cls.inactivo = crear_usuario('dormido', activo=False)

        cls.casa = crear_ubicacion(cls.usuario, 'Casa', '4.711000', '-74.072100')
        cls.oficina = crear_ubicacion(cls.usuario, 'Oficina', '4.600000', '-74.080000')

        cls.c1 = crear_cagada(cls.usuario, (2026, 11, 2, 7, 0), 10, 4, 1, cls.casa)
        cls.c2 = crear_cagada(cls.usuario, (2026, 11, 9, 7, 30), 6, 3, 1, cls.casa, visible=True)
        cls.c3 = crear_cagada(cls.usuario, (2026, 11, 4, 15, 0), 20, 5, 3, cls.oficina)
        cls.c4 = crear_cagada(cls.usuario, (2026, 12, 4, 22, 0), 3, 1, 2)

        crear_cagada(cls.otro, (2026, 11, 3, 9, 0), 45, 0, 10, visible=True)

    def setUp(self):

        self.client.force_login(self.usuario)

        respuesta = self.client.get(reverse('analytics'))

        self.assertEqual(respuesta.status_code, 200)

        self.contexto = respuesta.context

    # ---------------------------------------------------------
    # Fase A: resumen
    # ---------------------------------------------------------

    def test_resumen(self):

        resumen = self.contexto['resumen']

        self.assertEqual(resumen['total_cagadas'], 4)
        self.assertEqual(resumen['duracion_total'], minutos(39))
        self.assertEqual(resumen['duracion_promedio'], timedelta(minutes=9, seconds=45))
        self.assertEqual(resumen['cagada_mas_larga'], minutos(20))
        self.assertEqual(resumen['cagada_mas_corta'], minutos(3))
        self.assertEqual(resumen['calificacion_promedio'], Decimal('3.25'))
        self.assertEqual(resumen['primera_cagada'], self.c1.hora_inicio_cagada)
        self.assertEqual(resumen['ultima_cagada'], self.c4.hora_inicio_cagada)

    def test_mas_usadas_del_resumen(self):

        self.assertEqual(self.contexto['categoria_mas_usada'], 'Normal')
        self.assertEqual(self.contexto['ubicacion_mas_usada'], 'Casa')

    # ---------------------------------------------------------
    # Fase B: temporal
    # ---------------------------------------------------------

    def test_cagadas_por_dia(self):

        self.assertEqual(
            self.contexto['cagadas_por_dia'],
            {
                'Domingo': 0,
                'Lunes': 2,
                'Martes': 0,
                'Miércoles': 1,
                'Jueves': 0,
                'Viernes': 1,
                'Sábado': 0,
            }
        )

        # El orden de los días lo usa la plantilla
        self.assertEqual(
            list(self.contexto['cagadas_por_dia']),
            ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']
        )

        self.assertEqual(self.contexto['maximo_por_dia'], 2)

    def test_cagadas_por_hora(self):

        por_hora = self.contexto['cagadas_por_hora']

        self.assertEqual(list(por_hora), list(range(24)))
        self.assertEqual(
            {hora: cantidad for hora, cantidad in por_hora.items() if cantidad},
            {7: 2, 15: 1, 22: 1}
        )
        self.assertEqual(self.contexto['maximo_por_hora'], 2)

    def test_cagadas_por_mes(self):

        meses = [
            (fila['mes'].year, fila['mes'].month, fila['cantidad'])
            for fila in self.contexto['cagadas_por_mes']
        ]

        self.assertEqual(meses, [(2026, 11, 3), (2026, 12, 1)])
        self.assertEqual(self.contexto['maximo_por_mes'], 3)

    def test_promedios_por_dia(self):

        duracion = self.contexto['duracion_promedio_por_dia']
        calificacion = self.contexto['calificacion_promedio_por_dia']

        self.assertEqual(duracion['Lunes'], minutos(8))
        self.assertEqual(duracion['Miércoles'], minutos(20))
        self.assertEqual(duracion['Viernes'], minutos(3))
        self.assertIsNone(duracion['Martes'])
        self.assertEqual(len(duracion), 7)

        self.assertEqual(calificacion['Lunes'], Decimal('3.5'))
        self.assertEqual(calificacion['Miércoles'], Decimal('5'))
        self.assertIsNone(calificacion['Domingo'])
        self.assertEqual(len(calificacion), 7)

    def test_duracion_promedio_por_hora(self):

        por_hora = self.contexto['duracion_promedio_por_hora']

        self.assertEqual(list(por_hora), list(range(24)))
        self.assertEqual(por_hora[7], minutos(8))
        self.assertEqual(por_hora[15], minutos(20))
        self.assertEqual(por_hora[22], minutos(3))
        self.assertIsNone(por_hora[0])

    # ---------------------------------------------------------
    # Fase C: categorías
    # ---------------------------------------------------------

    def test_analitica_categorias(self):

        categorias = self.contexto['analitica_categorias']

        self.assertEqual([c['id'] for c in categorias], [1, 2, 3])
        self.assertEqual([c['nombre'] for c in categorias], ['Normal', 'Rápida', 'Larga'])
        self.assertEqual([c['cantidad'] for c in categorias], [2, 1, 1])
        self.assertEqual([c['porcentaje'] for c in categorias], [50, 25, 25])

        normal = categorias[0]

        self.assertEqual(normal['duracion_total'], minutos(16))
        self.assertEqual(normal['duracion_promedio'], minutos(8))
        self.assertEqual(normal['calificacion_promedio'], Decimal('3.5'))

    def test_extremos_de_categorias(self):

        contexto = self.contexto

        self.assertEqual(contexto['categoria_mayor_duracion_nombre'], 'Larga')
        self.assertEqual(contexto['categoria_mayor_duracion_valor'], minutos(20))

        self.assertEqual(contexto['categoria_mas_frecuente_nombre'], 'Normal')
        self.assertEqual(contexto['categoria_mas_frecuente_cantidad'], 2)

        self.assertEqual(contexto['categoria_mejor_calificada_nombre'], 'Larga')
        self.assertEqual(contexto['categoria_mejor_calificada_valor'], Decimal('5'))

        self.assertEqual(contexto['categoria_peor_calificada_nombre'], 'Rápida')
        self.assertEqual(contexto['categoria_peor_calificada_valor'], Decimal('1'))

    def test_distribucion_por_categoria(self):

        distribucion = {
            categoria: [(fila['calificacion'], fila['cantidad']) for fila in filas]
            for categoria, filas in self.contexto['distribucion_por_categoria'].items()
        }

        self.assertEqual(
            distribucion,
            {
                1: [(Decimal('3'), 1), (Decimal('4'), 1)],
                2: [(Decimal('1'), 1)],
                3: [(Decimal('5'), 1)],
            }
        )

    # ---------------------------------------------------------
    # Fase D: espacial
    # ---------------------------------------------------------

    def test_analitica_ubicaciones(self):

        ubicaciones = self.contexto['analitica_ubicaciones']

        self.assertEqual([u['nombre'] for u in ubicaciones], ['Casa', 'Oficina'])
        self.assertEqual([u['id'] for u in ubicaciones], [self.casa.id, self.oficina.id])
        self.assertEqual([u['cantidad'] for u in ubicaciones], [2, 1])
        self.assertEqual([u['porcentaje'] for u in ubicaciones], [50, 25])

        casa = ubicaciones[0]

        self.assertEqual(casa['duracion_total'], minutos(16))
        self.assertEqual(casa['duracion_promedio'], minutos(8))
        self.assertEqual(casa['calificacion_promedio'], Decimal('3.5'))
        self.assertEqual(casa['latitud'], Decimal('4.711000'))
        self.assertEqual(casa['longitud'], Decimal('-74.072100'))

    def test_extremos_de_ubicaciones(self):

        contexto = self.contexto

        self.assertEqual(contexto['ubicacion_mas_utilizada_nombre'], 'Casa')
        self.assertEqual(contexto['ubicacion_mas_utilizada_cantidad'], 2)

        self.assertEqual(contexto['ubicacion_mayor_duracion_nombre'], 'Oficina')
        self.assertEqual(contexto['ubicacion_mayor_duracion_valor'], minutos(20))

        self.assertEqual(contexto['ubicacion_menor_duracion_nombre'], 'Casa')
        self.assertEqual(contexto['ubicacion_menor_duracion_valor'], minutos(8))

        self.assertEqual(contexto['ubicacion_mejor_calificada_nombre'], 'Oficina')
        self.assertEqual(contexto['ubicacion_mejor_calificada_valor'], Decimal('5'))

        self.assertEqual(contexto['ubicacion_peor_calificada_nombre'], 'Casa')
        self.assertEqual(contexto['ubicacion_peor_calificada_valor'], Decimal('3.5'))

        # Tiempo total: Oficina 20 min > Casa 16 min
        self.assertEqual(contexto['ubicacion_mayor_tiempo_nombre'], 'Oficina')
        self.assertEqual(contexto['ubicacion_mayor_tiempo_valor'], minutos(20))

    # ---------------------------------------------------------
    # Comparación, racha y año
    # ---------------------------------------------------------

    def test_usuarios_comparables(self):

        self.assertEqual(
            list(self.contexto['usuarios_comparables']),
            [self.otro]
        )

    def test_racha_y_anio_en_el_contexto(self):

        self.assertIn('actual', self.contexto['racha'])
        self.assertTrue(self.contexto['hitos_racha'])
        self.assertIn('total', self.contexto['anual'])


class AnaliticaSinCagadasTests(TestCase):

    def test_usuario_sin_cagadas(self):

        self.client.force_login(crear_usuario('novato'))

        respuesta = self.client.get(reverse('analytics'))

        self.assertEqual(respuesta.status_code, 200)

        contexto = respuesta.context

        self.assertEqual(contexto['resumen']['total_cagadas'], 0)
        self.assertIsNone(contexto['resumen']['duracion_promedio'])

        self.assertIsNone(contexto['categoria_mas_usada'])
        self.assertIsNone(contexto['ubicacion_mas_usada'])

        self.assertEqual(contexto['maximo_por_dia'], 0)
        self.assertEqual(contexto['maximo_por_hora'], 0)
        self.assertEqual(contexto['maximo_por_mes'], 0)

        self.assertEqual(contexto['analitica_categorias'], [])
        self.assertEqual(contexto['analitica_ubicaciones'], [])
        self.assertEqual(contexto['distribucion_por_categoria'], {})

        for clave in (
            'categoria_mayor_duracion_nombre',
            'categoria_mas_frecuente_nombre',
            'categoria_mejor_calificada_nombre',
            'categoria_peor_calificada_nombre',
            'ubicacion_mas_utilizada_nombre',
            'ubicacion_mayor_duracion_nombre',
            'ubicacion_menor_duracion_nombre',
            'ubicacion_mejor_calificada_nombre',
            'ubicacion_peor_calificada_nombre',
            'ubicacion_mayor_tiempo_nombre',
        ):
            with self.subTest(clave=clave):
                self.assertIsNone(contexto[clave])

    def test_sin_sesion_manda_al_login(self):

        respuesta = self.client.get(reverse('analytics'))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('login'), respuesta['Location'])


class EmpatesTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('empatado')

        cls.zeta = crear_ubicacion(cls.usuario, 'Zeta', '4.700000', '-74.000000')
        cls.alfa = crear_ubicacion(cls.usuario, 'Alfa', '4.710000', '-74.010000')

        # Categorías 4 (Difícil) y 2 (Rápida): misma cantidad, duración y nota
        # Lugares Zeta y Alfa: misma cantidad, duración y nota
        crear_cagada(cls.usuario, (2026, 11, 2, 8, 0), 5, 3, 4, cls.zeta)
        crear_cagada(cls.usuario, (2026, 11, 3, 8, 0), 5, 3, 2, cls.alfa)

    def test_categorias_empatadas_gana_la_de_menor_numero(self):

        resultado = services.analitica_categorias(
            Cagada.objects.filter(usuario=self.usuario),
            2
        )

        for clave in (
            'categoria_mayor_duracion_nombre',
            'categoria_mas_frecuente_nombre',
            'categoria_mejor_calificada_nombre',
            'categoria_peor_calificada_nombre',
        ):
            with self.subTest(clave=clave):
                self.assertEqual(resultado[clave], 'Rápida')

    def test_lugares_empatados_van_por_nombre(self):

        resultado = services.analitica_espacial(
            Cagada.objects.filter(usuario=self.usuario),
            2
        )

        self.assertEqual(
            [u['nombre'] for u in resultado['analitica_ubicaciones']],
            ['Alfa', 'Zeta']
        )

        for clave in (
            'ubicacion_mas_utilizada_nombre',
            'ubicacion_mayor_duracion_nombre',
            'ubicacion_menor_duracion_nombre',
            'ubicacion_mejor_calificada_nombre',
            'ubicacion_peor_calificada_nombre',
            'ubicacion_mayor_tiempo_nombre',
        ):
            with self.subTest(clave=clave):
                self.assertEqual(resultado[clave], 'Alfa')


class ExtremoTests(TestCase):

    def test_ignora_none_y_desempata_con_el_primero(self):

        filas = [
            {'nombre': 'a', 'valor': None},
            {'nombre': 'b', 'valor': 2},
            {'nombre': 'c', 'valor': 2},
            {'nombre': 'd', 'valor': 1},
        ]

        self.assertEqual(services.extremo(filas, 'valor')['nombre'], 'b')
        self.assertEqual(services.extremo(filas, 'valor', mayor=False)['nombre'], 'd')

    def test_sin_datos_devuelve_none(self):

        self.assertIsNone(services.extremo([], 'valor'))
        self.assertIsNone(services.extremo([{'valor': None}], 'valor'))

    def test_porcentaje(self):

        self.assertEqual(services.porcentaje(1, 4), 25)
        self.assertEqual(services.porcentaje(3, 0), 0)


class ConsultasTests(TestCase):

    def test_numero_de_consultas(self):

        usuario = crear_usuario('contador')
        casa = crear_ubicacion(usuario, 'Casa', '4.711000', '-74.072100')

        for dia in range(1, 6):
            crear_cagada(usuario, (2026, 11, dia, 8, 0), 5, 3, dia, casa)

        peticion = RequestFactory().get(reverse('analytics'))
        peticion.user = usuario

        with CaptureQueriesContext(connection) as consultas:
            respuesta = analytics(peticion)

        self.assertEqual(respuesta.status_code, 200)
        self.assertLessEqual(len(consultas), MAXIMO_CONSULTAS)
