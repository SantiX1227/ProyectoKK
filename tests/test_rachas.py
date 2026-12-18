"""
Tests de la racha diaria (apps/cagadas/rachas.py).

Se ejecutan con:
    python manage.py test apps.cagadas

Django crea una base de datos de pruebas aparte (test_<nombre>) y la borra
al terminar: los datos reales no se tocan.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from apps.cagadas.models import Cagada
from apps.cagadas.rachas import (
    HITOS_RACHA,
    calcular_rachas,
    racha_mas_larga,
    resumen_racha,
)


BOGOTA = ZoneInfo('America/Bogota')

# "Hoy" fijo: resumen_racha recibe la fecha, así los tests no dependen del reloj
HOY = date(2026, 12, 18)


def hace(dias):
    """Fecha de hace `dias` días respecto a HOY."""

    return HOY - timedelta(days=dias)


# =========================================================
# calcular_rachas: solo agrupa fechas, no necesita base de datos
# =========================================================

class CalcularRachasTests(SimpleTestCase):

    def test_sin_dias_no_hay_rachas(self):

        self.assertEqual(
            calcular_rachas([]),
            []
        )

    def test_agrupa_dias_seguidos_y_separa_los_huecos(self):

        dias = [
            date(2026, 11, 1),
            date(2026, 11, 2),
            date(2026, 11, 3),
            date(2026, 11, 5),
            date(2026, 11, 7),
            date(2026, 11, 8),
        ]

        rachas = calcular_rachas(dias)

        self.assertEqual(
            [
                (racha['inicio'].day, racha['fin'].day, racha['dias'])
                for racha in rachas
            ],
            [
                (1, 3, 3),
                (5, 5, 1),
                (7, 8, 2),
            ]
        )

    def test_cruza_el_cambio_de_mes(self):

        rachas = calcular_rachas([
            date(2026, 11, 30),
            date(2026, 12, 1),
        ])

        self.assertEqual(len(rachas), 1)
        self.assertEqual(rachas[0]['dias'], 2)


# =========================================================
# resumen_racha y racha_mas_larga: con cagadas en la base de pruebas
# =========================================================

class ResumenRachaTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        Usuario = get_user_model()

        cls.usuario = Usuario.objects.create_user(
            username='racha',
            email='racha@example.com',
            password='clave-de-prueba-123'
        )

        cls.otro = Usuario.objects.create_user(
            username='otro',
            email='otro@example.com',
            password='clave-de-prueba-123'
        )

    def crear(self, fecha, hora=time(9, 0), usuario=None, visible=False):
        """Una cagada de 5 minutos que empieza ese día a esa hora (hora de Bogotá)."""

        inicio = datetime.combine(
            fecha,
            hora,
            tzinfo=BOGOTA
        )

        return Cagada.objects.create(
            usuario=usuario or self.usuario,
            hora_inicio_cagada=inicio,
            hora_final_cagada=inicio + timedelta(minutes=5),
            calificacion=3,
            color='#8B4513',
            visible_para_otros=visible,
        )

    def resumen(self):

        return resumen_racha(
            Cagada.objects.filter(usuario=self.usuario),
            hoy=HOY
        )

    # ---------------------------------------------------------
    # Estados
    # ---------------------------------------------------------

    def test_sin_cagadas(self):

        racha = self.resumen()

        self.assertEqual(racha['actual'], 0)
        self.assertEqual(racha['estado'], 'apagada')
        self.assertIsNone(racha['mejor'])
        self.assertEqual(racha['total_rachas'], 0)
        self.assertIsNone(racha['media'])
        self.assertIsNone(racha['porcentaje_dias_activos'])
        self.assertEqual(racha['siguiente_hito'], HITOS_RACHA[0])

    def test_activa_si_hoy_hay_cagada(self):

        for dias in (0, 1, 2):
            self.crear(hace(dias))

        racha = self.resumen()

        self.assertEqual(racha['estado'], 'activa')
        self.assertEqual(racha['actual'], 3)
        self.assertTrue(racha['es_record'])
        self.assertEqual(racha['siguiente_hito'], 7)
        self.assertEqual(racha['faltan_para_hito'], 4)

    def test_en_peligro_si_la_ultima_fue_ayer(self):

        self.crear(hace(1))
        self.crear(hace(2))

        racha = self.resumen()

        self.assertEqual(racha['estado'], 'en_peligro')
        self.assertEqual(racha['actual'], 2)

    def test_apagada_si_la_ultima_fue_antes_de_ayer(self):

        self.crear(hace(2))

        racha = self.resumen()

        self.assertEqual(racha['estado'], 'apagada')
        self.assertEqual(racha['actual'], 0)
        self.assertEqual(len(racha['pasadas']), 1)
        self.assertFalse(racha['es_record'])

    def test_varias_cagadas_el_mismo_dia_cuentan_un_dia(self):

        for hora in (time(8, 0), time(13, 0), time(21, 0)):
            self.crear(HOY, hora=hora)

        racha = self.resumen()

        self.assertEqual(racha['actual'], 1)
        self.assertEqual(racha['dias_activos'], 1)

    # ---------------------------------------------------------
    # Récord y rachas pasadas
    # ---------------------------------------------------------

    def test_record_anterior_mas_largo_que_la_actual(self):

        # Pasada de 3 días (hace 10, 9 y 8) y actual de 2 (ayer y hoy)
        for dias in (10, 9, 8, 1, 0):
            self.crear(hace(dias))

        racha = self.resumen()

        self.assertEqual(racha['actual'], 2)
        self.assertEqual(racha['mejor']['dias'], 3)
        self.assertFalse(racha['es_record'])

        # La racha en curso no aparece entre las pasadas
        self.assertEqual(
            [pasada['dias'] for pasada in racha['pasadas']],
            [3]
        )

    def test_en_un_empate_el_record_es_la_racha_en_curso(self):

        # Pasada de 2 días y actual de 2 días
        for dias in (10, 9, 1, 0):
            self.crear(hace(dias))

        racha = self.resumen()

        self.assertTrue(racha['mejor']['es_actual'])
        self.assertTrue(racha['es_record'])

    def test_pasadas_de_la_mas_reciente_a_la_mas_antigua(self):

        for dias in (20, 15, 14, 10, 0):
            self.crear(hace(dias))

        racha = self.resumen()

        self.assertEqual(
            [pasada['fin'] for pasada in racha['pasadas']],
            [hace(10), hace(14), hace(20)]
        )

    # ---------------------------------------------------------
    # Totales, porcentaje y metas
    # ---------------------------------------------------------

    def test_totales_media_y_porcentaje_de_dias_activos(self):

        # Primera hace 9 días -> 10 días transcurridos; 5 días con cagada
        for dias in (9, 8, 5, 1, 0):
            self.crear(hace(dias))

        racha = self.resumen()

        self.assertEqual(racha['dias_activos'], 5)
        self.assertEqual(racha['total_rachas'], 3)
        self.assertEqual(racha['media'], 1.7)
        self.assertEqual(racha['porcentaje_dias_activos'], 50)

    def test_todas_las_metas_superadas(self):

        ultimo_hito = HITOS_RACHA[-1]

        Cagada.objects.bulk_create([
            Cagada(
                usuario=self.usuario,
                hora_inicio_cagada=datetime.combine(hace(dias), time(9, 0), tzinfo=BOGOTA),
                hora_final_cagada=datetime.combine(hace(dias), time(9, 5), tzinfo=BOGOTA),
                calificacion=3,
                color='#8B4513',
            )
            for dias in range(ultimo_hito)
        ])

        racha = self.resumen()

        self.assertEqual(racha['actual'], ultimo_hito)
        self.assertIsNone(racha['siguiente_hito'])
        self.assertIsNone(racha['faltan_para_hito'])
        self.assertEqual(racha['progreso_hito'], 100)

    # ---------------------------------------------------------
    # Zona horaria
    # ---------------------------------------------------------

    def test_una_cagada_a_las_23_50_cuenta_para_ese_dia(self):

        # 23:50 de ayer en Bogotá son las 04:50 de hoy en UTC
        self.crear(hace(1), hora=time(23, 50))

        racha = self.resumen()

        self.assertEqual(racha['estado'], 'en_peligro')
        self.assertEqual(racha['mejor']['fin'], hace(1))

    # ---------------------------------------------------------
    # Filtros: solo las del usuario y, en la comparación, solo públicas
    # ---------------------------------------------------------

    def test_no_cuenta_cagadas_de_otro_usuario(self):

        self.crear(HOY, usuario=self.otro)

        self.assertEqual(self.resumen()['actual'], 0)

    def test_racha_mas_larga_sin_cagadas_es_none(self):

        self.assertIsNone(
            racha_mas_larga(Cagada.objects.none())
        )

    def test_racha_mas_larga_incluye_la_racha_en_curso(self):

        for dias in (10, 2, 1, 0):
            self.crear(hace(dias))

        self.assertEqual(
            racha_mas_larga(Cagada.objects.filter(usuario=self.usuario)),
            3
        )

    def test_una_cagada_privada_corta_la_racha_publica(self):

        self.crear(hace(2), visible=True)
        self.crear(hace(1), visible=False)
        self.crear(HOY, visible=True)

        todas = Cagada.objects.filter(usuario=self.usuario)

        self.assertEqual(racha_mas_larga(todas), 3)
        self.assertEqual(
            racha_mas_larga(todas.filter(visible_para_otros=True)),
            1
        )