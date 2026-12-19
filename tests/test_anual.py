"""
Tests del resumen del año en curso (apps/cagadas/anual.py).

Se ejecutan con:
    python manage.py test tests.test_anual    (solo estos)
    python manage.py test                      (todos)
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.anual import (
    MARGEN_INFERIOR,
    MARGEN_SUPERIOR,
    resumen_anual,
)
from apps.cagadas.models import Cagada


BOGOTA = ZoneInfo('America/Bogota')

# "Hoy" fijo: resumen_anual recibe la fecha, así los tests no dependen del reloj
HOY = date(2026, 12, 18)


class ResumenAnualTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = get_user_model().objects.create_user(
            username='usuaria',
            email='usuaria@example.com',
            password='clave-de-prueba-123'
        )

    def crear(self, fecha, hora=time(10, 0), usuario=None):
        """Cagada de 5 minutos el día y la hora (de Bogotá) indicados."""

        inicio = datetime.combine(fecha, hora, tzinfo=BOGOTA)

        return Cagada.objects.create(
            usuario=usuario or self.usuaria,
            hora_inicio_cagada=inicio,
            hora_final_cagada=inicio + timedelta(minutes=5),
            calificacion=3,
            color='#8B4513',
        )

    def resumen(self, hoy=HOY):

        return resumen_anual(
            Cagada.objects.filter(usuario=self.usuaria),
            hoy=hoy
        )

    # ---------------------------------------------------------
    # Totales y promedio
    # ---------------------------------------------------------

    def test_sin_cagadas(self):

        resumen = self.resumen()

        self.assertEqual(resumen['anio'], 2026)
        self.assertEqual(resumen['total'], 0)
        self.assertEqual(resumen['promedio_diario'], 0)
        self.assertEqual(resumen['proyeccion'], 0)
        self.assertEqual(resumen['dias_activos'], 0)
        self.assertIsNone(resumen['mes_record'])
        self.assertIsNone(resumen['anio_anterior'])

    def test_cuenta_solo_las_del_año_en_curso(self):

        self.crear(date(2025, 12, 31))
        self.crear(date(2026, 1, 1))
        self.crear(date(2026, 6, 15))
        self.crear(HOY)

        self.assertEqual(self.resumen()['total'], 3)

    def test_promedio_y_proyeccion(self):

        # 18 de diciembre: día 352 de 365
        for dia in range(1, 177):
            self.crear(date(2026, 1, 1) + timedelta(days=dia * 2 - 2))

        resumen = self.resumen()

        self.assertEqual(resumen['total'], 176)
        self.assertEqual(resumen['dias_transcurridos'], 352)
        self.assertEqual(resumen['dias_del_anio'], 365)
        self.assertEqual(resumen['progreso_anio'], 96)
        self.assertAlmostEqual(resumen['promedio_diario'], 0.5)
        self.assertEqual(resumen['proyeccion'], 182)

    def test_dias_activos_con_varias_el_mismo_dia(self):

        self.crear(HOY, time(8, 0))
        self.crear(HOY, time(20, 0))
        self.crear(HOY - timedelta(days=1))

        resumen = self.resumen()

        self.assertEqual(resumen['total'], 3)
        self.assertEqual(resumen['dias_activos'], 2)
        self.assertEqual(resumen['porcentaje_dias_activos'], 1)

    def test_no_cuenta_las_de_otro_usuario(self):

        otra = get_user_model().objects.create_user(
            username='otra',
            email='otra@example.com',
            password='clave-de-prueba-123'
        )

        self.crear(HOY, usuario=otra)

        self.assertEqual(self.resumen()['total'], 0)

    # ---------------------------------------------------------
    # Fechas límite
    # ---------------------------------------------------------

    def test_el_1_de_enero_ya_cuenta_como_un_dia(self):

        primero = date(2027, 1, 1)

        self.crear(primero)

        resumen = self.resumen(hoy=primero)

        self.assertEqual(resumen['anio'], 2027)
        self.assertEqual(resumen['dias_transcurridos'], 1)
        self.assertEqual(resumen['promedio_diario'], 1)
        self.assertEqual(resumen['proyeccion'], 365)

    def test_año_bisiesto(self):

        resumen = self.resumen(hoy=date(2028, 12, 31))

        self.assertEqual(resumen['dias_del_anio'], 366)
        self.assertEqual(resumen['dias_transcurridos'], 366)
        self.assertEqual(resumen['progreso_anio'], 100)

    def test_la_noche_del_31_de_diciembre_cuenta_en_su_año(self):

        # 23:50 en Bogotá ya es 1 de enero en UTC: debe contar para 2025
        self.crear(date(2025, 12, 31), time(23, 50))

        self.assertEqual(self.resumen()['total'], 0)
        self.assertEqual(
            self.resumen(hoy=date(2025, 12, 31))['total'],
            1
        )

    # ---------------------------------------------------------
    # Meses
    # ---------------------------------------------------------

    def test_reparto_por_mes(self):

        self.crear(date(2026, 1, 10))
        self.crear(date(2026, 1, 20))
        self.crear(date(2026, 12, 1))

        por_mes = self.resumen()['por_mes']

        self.assertEqual(len(por_mes), 12)
        self.assertEqual(por_mes[0]['cantidad'], 2)
        self.assertEqual(por_mes[11]['cantidad'], 1)
        self.assertEqual(self.resumen()['maximo_mes'], 2)

    def test_meses_futuros_y_mes_actual(self):

        por_mes = self.resumen(hoy=date(2026, 3, 5))['por_mes']

        self.assertEqual(
            [mes['es_futuro'] for mes in por_mes].count(True),
            9
        )
        self.assertTrue(por_mes[2]['es_actual'])
        self.assertFalse(por_mes[1]['es_actual'])

    def test_mes_record_en_empate_gana_el_mas_reciente(self):

        self.crear(date(2026, 2, 1))
        self.crear(date(2026, 5, 1))
        self.crear(date(2026, 9, 1))
        self.crear(date(2026, 9, 2))
        self.crear(date(2026, 11, 1))
        self.crear(date(2026, 11, 2))

        self.assertEqual(
            self.resumen()['mes_record']['mes'],
            date(2026, 11, 1)
        )

    def test_grafica_de_linea_por_mes(self):

        self.crear(date(2026, 1, 10))
        self.crear(date(2026, 1, 20))
        self.crear(date(2026, 2, 5))

        resumen = self.resumen(hoy=date(2026, 3, 5))
        enero, febrero, marzo, abril = resumen['por_mes'][:4]

        # x: centro de cada una de las 12 columnas
        self.assertEqual(enero['x'], 4.17)
        self.assertEqual(resumen['por_mes'][11]['x'], 95.83)

        # y: 0 arriba; el máximo y el cero respetan los márgenes
        self.assertEqual(enero['y'], MARGEN_SUPERIOR)
        self.assertEqual(marzo['y'], 100 - MARGEN_INFERIOR)
        self.assertLess(enero['y'], febrero['y'])
        self.assertLess(febrero['y'], marzo['y'])

        grafica = resumen['grafica']

        # La línea llega hasta el mes actual (marzo): 3 puntos
        self.assertEqual(
            grafica['linea'],
            f"{enero['x']},{enero['y']} {febrero['x']},{febrero['y']} {marzo['x']},{marzo['y']}"
        )
        self.assertTrue(grafica['area'].startswith(f"{enero['x']},100 "))
        self.assertTrue(grafica['area'].endswith(f" {marzo['x']},100"))

        # Promedio de los meses que ya llegaron: 3 cagadas / 3 meses
        self.assertEqual(grafica['promedio'], 1)

    def test_grafica_sin_cagadas_queda_abajo(self):

        resumen = self.resumen()

        self.assertTrue(
            all(mes['y'] == 100 - MARGEN_INFERIOR for mes in resumen['por_mes'])
        )
        self.assertEqual(resumen['grafica']['promedio'], 0)

    # ---------------------------------------------------------
    # Año anterior a la misma fecha
    # ---------------------------------------------------------

    def test_comparacion_con_el_año_anterior(self):

        # 2025: 4 hasta el 18 de diciembre y 1 después
        for mes in (1, 3, 6, 12):
            self.crear(date(2025, mes, 18))

        self.crear(date(2025, 12, 25))

        # 2026: 5 cagadas
        for mes in (1, 2, 3, 4, 5):
            self.crear(date(2026, mes, 1))

        anterior = self.resumen()['anio_anterior']

        self.assertEqual(anterior['anio'], 2025)
        self.assertEqual(anterior['total'], 5)
        self.assertEqual(anterior['misma_fecha'], 4)
        self.assertEqual(anterior['diferencia'], 25)

    def test_el_año_anterior_empezo_a_registrar_mas_tarde(self):

        # En 2025 solo hay una del 30 de diciembre: a esta fecha llevaba 0
        self.crear(date(2025, 12, 30))

        anterior = self.resumen()['anio_anterior']

        self.assertEqual(anterior['misma_fecha'], 0)
        self.assertIsNone(anterior['diferencia'])

    def test_29_de_febrero_se_compara_con_el_28(self):

        self.crear(date(2027, 2, 28))
        self.crear(date(2028, 2, 29))

        anterior = self.resumen(hoy=date(2028, 2, 29))['anio_anterior']

        self.assertEqual(anterior['misma_fecha'], 1)
        self.assertEqual(anterior['diferencia'], 0)


# =========================================================
# Tarjeta «Tu año» en la landing
# =========================================================

class TarjetaAnioLandingTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = get_user_model().objects.create_user(
            username='usuaria',
            email='usuaria@example.com',
            password='clave-de-prueba-123'
        )

    def setUp(self):

        self.client.force_login(self.usuaria)

    def test_la_landing_muestra_el_año_con_todas_las_cagadas(self):

        ahora = timezone.now() - timedelta(hours=1)

        # Una pública y una privada: cuentan las dos
        for visible in (True, False):
            Cagada.objects.create(
                usuario=self.usuaria,
                hora_inicio_cagada=ahora,
                hora_final_cagada=ahora + timedelta(minutes=5),
                calificacion=3,
                color='#8B4513',
                visible_para_otros=visible,
            )

        respuesta = self.client.get(reverse('home'))

        self.assertContains(respuesta, 'id="anio-landing"')
        self.assertEqual(respuesta.context['anual']['total'], 2)

    def test_sin_cagadas_invita_a_estrenar_el_año(self):

        respuesta = self.client.get(reverse('home'))

        self.assertContains(respuesta, 'Aún no hay cagadas este año.')

    def test_la_analitica_tiene_la_seccion_del_año(self):

        # Sin cagadas la analítica muestra su pantalla vacía: hace falta una
        ahora = timezone.now() - timedelta(hours=1)

        Cagada.objects.create(
            usuario=self.usuaria,
            hora_inicio_cagada=ahora,
            hora_final_cagada=ahora + timedelta(minutes=5),
            calificacion=3,
            color='#8B4513',
        )

        respuesta = self.client.get(reverse('analytics'))

        self.assertContains(respuesta, 'id="anio"')
        self.assertContains(respuesta, 'href="#anio"')
        self.assertEqual(len(respuesta.context['anual']['por_mes']), 12)
