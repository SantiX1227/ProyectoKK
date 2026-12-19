"""
Tests de la evolución en el tiempo (apps/analytics/evolucion.py y sección #evolucion).

Se ejecutan con:
    python manage.py test tests.test_evolucion    (solo estos)
    python manage.py test                          (todos)

Reglas que vigilan:
- Últimas 12 semanas (de lunes a domingo) o 12 meses, según la hora de Bogotá.
- Cuenta todas las cagadas del usuario (públicas y privadas), nunca las ajenas
  ni las anteriores a la ventana.
- Los periodos sin cagadas no tienen punto y la línea se corta ahí.
- Los promedios de la leyenda son de todas las cagadas de la ventana.
- La calificación usa la escala fija 0-5.
- ?evolucion= desconocido vuelve a semanas.
- Categorías: las 4 más usadas de la ventana con color propio (empate → menor
  número) y el resto en «Otras»; los segmentos de cada periodo suman 100 %.
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.analytics.evolucion import (
    CANTIDAD_PERIODOS,
    CATEGORIAS_DESTACADAS,
    PORCENTAJE_MINIMO_TEXTO,
    PERIODO_EVOLUCION_POR_DEFECTO,
    evolucion,
)
from apps.cagadas.anual import MARGEN_INFERIOR, MARGEN_SUPERIOR
from apps.cagadas.models import Cagada


BOGOTA = ZoneInfo('America/Bogota')

# Miércoles: la semana actual empieza el lunes 14 de diciembre
HOY = date(2026, 12, 16)


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123',
    )


def crear_cagada(usuario, inicio, minutos, calificacion, visible=False, categoria=1):
    """`inicio` es una tupla (año, mes, día, hora, minuto) en hora de Bogotá."""

    hora_inicio = datetime(*inicio, tzinfo=BOGOTA)

    return Cagada.objects.create(
        usuario=usuario,
        hora_inicio_cagada=hora_inicio,
        hora_final_cagada=hora_inicio + timedelta(minutes=minutos),
        calificacion=calificacion,
        categorizacion=categoria,
        color='#8B4513',
        visible_para_otros=visible,
    )


class EvolucionSemanasTests(TestCase):
    """
    Semana del 14 dic (actual): 10 min nota 4 y 20 min nota 2 → 15 min, nota 3
    Semana del 7 dic: nada
    Semana del 30 nov: 6 min nota 5
    Fuera de la ventana (1 sep) y de otro usuario: no cuentan.
    """

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('evolutivo')

        crear_cagada(cls.usuario, (2026, 12, 14, 8, 0), 10, 4)
        crear_cagada(cls.usuario, (2026, 12, 15, 9, 0), 20, 2, visible=True)
        crear_cagada(cls.usuario, (2026, 11, 30, 7, 0), 6, 5)
        crear_cagada(cls.usuario, (2026, 9, 1, 7, 0), 50, 0)

        crear_cagada(crear_usuario('ajeno'), (2026, 12, 14, 8, 0), 40, 1, visible=True)

    def setUp(self):

        self.datos = evolucion(
            Cagada.objects.filter(usuario=self.usuario),
            'semanas',
            hoy=HOY
        )

        self.periodos = self.datos['periodos']

    def periodo(self, inicio):

        return next(p for p in self.periodos if p['inicio'] == inicio)

    def test_doce_semanas_de_lunes(self):

        inicios = [p['inicio'] for p in self.periodos]

        self.assertEqual(len(inicios), CANTIDAD_PERIODOS)
        self.assertEqual(inicios[0], date(2026, 9, 28))
        self.assertEqual(inicios[-1], date(2026, 12, 14))
        self.assertTrue(all(inicio.weekday() == 0 for inicio in inicios))

        self.assertEqual(
            [p['es_actual'] for p in self.periodos],
            [False] * 11 + [True]
        )

    def test_valores_por_semana(self):

        actual = self.periodo(date(2026, 12, 14))

        self.assertEqual(actual['cantidad'], 2)
        self.assertEqual(actual['duracion_promedio'], timedelta(minutes=15))
        self.assertEqual(actual['calificacion_promedio'], Decimal('3'))

        vacia = self.periodo(date(2026, 12, 7))

        self.assertEqual(vacia['cantidad'], 0)
        self.assertIsNone(vacia['duracion_promedio'])

        self.assertEqual(self.periodo(date(2026, 11, 30))['cantidad'], 1)

    def test_no_cuenta_ajenas_ni_fuera_de_la_ventana(self):

        self.assertEqual(self.datos['total'], 3)

    def test_promedios_de_toda_la_ventana(self):

        # (10 + 20 + 6) / 3 = 12 min; (4 + 2 + 5) / 3 ≈ 3,67
        self.assertEqual(self.datos['duracion']['promedio'], timedelta(minutes=12))
        self.assertAlmostEqual(self.datos['calificacion']['promedio'], 11 / 3)

    def test_puntos_y_tramos(self):

        puntos = self.datos['duracion']['puntos']

        self.assertEqual(len(puntos), CANTIDAD_PERIODOS)
        self.assertEqual(puntos[-1]['valor'], timedelta(minutes=15))
        self.assertIsNone(puntos[-2]['valor'])
        self.assertIsNone(puntos[-2]['y'])

        # La semana más larga queda arriba del todo
        self.assertEqual(puntos[-1]['y'], MARGEN_SUPERIOR)

        # 30 nov y 14 dic están separadas por una semana vacía: dos tramos
        self.assertEqual(len(self.datos['duracion']['tramos']), 2)

    def test_calificacion_con_escala_fija(self):

        puntos = self.datos['calificacion']['puntos']

        # Nota 5 arriba del todo; nota 3 al 60 % de la altura útil
        self.assertEqual(puntos[-3]['y'], MARGEN_SUPERIOR)
        self.assertEqual(
            puntos[-1]['y'],
            round(100 - MARGEN_INFERIOR - 0.6 * (100 - MARGEN_SUPERIOR - MARGEN_INFERIOR), 1)
        )

    def test_tramos_contiguos_se_unen(self):

        crear_cagada(self.usuario, (2026, 12, 8, 8, 0), 5, 3)

        datos = evolucion(
            Cagada.objects.filter(usuario=self.usuario),
            'semanas',
            hoy=HOY
        )

        self.assertEqual(len(datos['duracion']['tramos']), 1)
        self.assertEqual(datos['duracion']['tramos'][0]['linea'].count(','), 3)


class EvolucionZonaHorariaTests(TestCase):

    def test_la_semana_se_decide_con_la_hora_de_bogota(self):

        usuario = crear_usuario('nocturno')

        # Domingo 13 dic 23:30 en Bogotá (ya es lunes 14 en UTC): semana del 7
        crear_cagada(usuario, (2026, 12, 13, 23, 30), 5, 3)
        # Lunes 14 dic 00:30 en Bogotá: semana del 14
        crear_cagada(usuario, (2026, 12, 14, 0, 30), 5, 3)

        periodos = evolucion(
            Cagada.objects.filter(usuario=usuario),
            'semanas',
            hoy=HOY
        )['periodos']

        self.assertEqual(periodos[-1]['cantidad'], 1)
        self.assertEqual(periodos[-2]['cantidad'], 1)


class EvolucionMesesTests(TestCase):

    def test_doce_meses_hasta_el_actual(self):

        usuario = crear_usuario('mensual')

        crear_cagada(usuario, (2026, 12, 1, 8, 0), 10, 4)
        crear_cagada(usuario, (2026, 11, 30, 23, 0), 4, 2)
        crear_cagada(usuario, (2025, 12, 31, 8, 0), 9, 1)

        datos = evolucion(
            Cagada.objects.filter(usuario=usuario),
            'meses',
            hoy=HOY
        )

        inicios = [p['inicio'] for p in datos['periodos']]

        self.assertEqual(inicios[0], date(2026, 1, 1))
        self.assertEqual(inicios[-1], date(2026, 12, 1))
        self.assertEqual([p['cantidad'] for p in datos['periodos']][-2:], [1, 1])

        # Diciembre de 2025 queda fuera de la ventana
        self.assertEqual(datos['total'], 2)

    def test_cambio_de_anio(self):

        datos = evolucion(
            Cagada.objects.none(),
            'meses',
            hoy=date(2027, 1, 31)
        )

        inicios = [p['inicio'] for p in datos['periodos']]

        self.assertEqual(inicios[0], date(2026, 2, 1))
        self.assertEqual(inicios[-1], date(2027, 1, 1))


class EvolucionSinDatosTests(TestCase):

    def test_sin_cagadas(self):

        datos = evolucion(Cagada.objects.none(), 'semanas', hoy=HOY)

        self.assertEqual(datos['total'], 0)
        self.assertEqual(datos['duracion']['tramos'], [])
        self.assertIsNone(datos['duracion']['promedio'])
        self.assertIsNone(datos['calificacion']['y_promedio'])

    def test_periodo_desconocido_vuelve_al_por_defecto(self):

        datos = evolucion(Cagada.objects.none(), 'decadas', hoy=HOY)

        self.assertEqual(datos['periodo'], PERIODO_EVOLUCION_POR_DEFECTO)


class EvolucionVistaTests(TestCase):

    def setUp(self):

        self.usuario = crear_usuario('vista_evolucion')
        self.client.force_login(self.usuario)

    def test_seccion_y_selector(self):

        hoy = datetime.now(BOGOTA)

        crear_cagada(self.usuario, (hoy.year, hoy.month, hoy.day, 0, 5), 7, 4)

        respuesta = self.client.get(reverse('analytics'), {'evolucion': 'meses'})

        self.assertEqual(respuesta.context['evolucion']['periodo'], 'meses')
        self.assertContains(respuesta, 'id="evolucion"')
        self.assertContains(respuesta, 'href="#evolucion"')
        self.assertContains(respuesta, 'href="?evolucion=semanas#evolucion"')
        self.assertContains(respuesta, 'Promedio del periodo')

    def test_el_selector_cambia_la_seccion_sin_recargar(self):

        # main.js usa data-actualizar-seccion para cambiar solo #evolucion
        hoy = datetime.now(BOGOTA)

        crear_cagada(self.usuario, (hoy.year, hoy.month, hoy.day, 0, 5), 7, 4)

        respuesta = self.client.get(reverse('analytics'))

        for periodo in ('semanas', 'meses'):

            with self.subTest(periodo=periodo):

                self.assertRegex(
                    respuesta.content.decode(),
                    rf'href="\?evolucion={periodo}#evolucion"\s+'
                    r'data-actualizar-seccion="evolucion"'
                )

    def test_por_defecto_semanas(self):

        crear_cagada(self.usuario, (2026, 1, 5, 8, 0), 7, 4)

        respuesta = self.client.get(reverse('analytics'))

        self.assertEqual(respuesta.context['evolucion']['periodo'], 'semanas')


class CategoriasEvolucionTests(TestCase):
    """
    Ventana de semanas con HOY = 16 dic:

    Semana del 14 dic: Normal (1) ×3, Rápida (2) ×1          → 4
    Semana del 7 dic:  Larga (3) ×2, Difícil (4) ×1,
                       Tranquila (5) ×1, Explosiva (6) ×1   → 5
    Semana del 30 nov: nada

    Totales: Normal 3, Larga 2 y, empatadas a 1, Rápida, Difícil, Tranquila
    y Explosiva → destacadas: Normal, Larga, Rápida, Difícil; Otras: el resto.
    """

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('categorico')

        for dia, categoria in (
            (14, 1), (14, 1), (15, 1), (16, 2),
            (7, 3), (8, 3), (9, 4), (10, 5), (11, 6),
        ):
            crear_cagada(cls.usuario, (2026, 12, dia, 8, 0), 5, 3, categoria=categoria)

    def setUp(self):

        self.categorias = evolucion(
            Cagada.objects.filter(usuario=self.usuario),
            'semanas',
            hoy=HOY
        )['categorias']

        self.barras = self.categorias['barras']

    def test_leyenda_con_las_mas_usadas_y_otras(self):

        self.assertEqual(
            [(item['indice'], item['nombre']) for item in self.categorias['leyenda']],
            [(1, 'Normal'), (2, 'Larga'), (3, 'Rápida'), (4, 'Difícil'), (5, 'Otras')]
        )
        self.assertEqual(len(self.categorias['leyenda']), CATEGORIAS_DESTACADAS + 1)

    def test_una_barra_por_periodo(self):

        self.assertEqual(len(self.barras), CANTIDAD_PERIODOS)
        self.assertTrue(self.barras[-1]['es_actual'])
        self.assertEqual(
            [barra['total'] for barra in self.barras[-3:]],
            [0, 5, 4]
        )
        self.assertEqual(self.barras[-3]['segmentos'], [])

    def test_segmentos_de_la_semana_actual(self):

        segmentos = self.barras[-1]['segmentos']

        self.assertEqual(
            [(s['nombre'], s['cantidad'], s['porcentaje']) for s in segmentos],
            [('Normal', 3, 75), ('Rápida', 1, 25)]
        )

    def test_otras_agrupa_el_resto(self):

        segmentos = self.barras[-2]['segmentos']

        self.assertEqual(
            [(s['indice'], s['nombre'], s['cantidad']) for s in segmentos],
            [(2, 'Larga', 2), (4, 'Difícil', 1), (5, 'Otras', 2)]
        )

    def test_los_segmentos_suman_cien(self):

        for barra in self.barras:

            if barra['total']:
                with self.subTest(inicio=barra['inicio']):
                    self.assertAlmostEqual(
                        sum(s['porcentaje'] for s in barra['segmentos']),
                        100
                    )

    def test_texto_solo_en_segmentos_anchos(self):

        for barra in self.barras:
            for segmento in barra['segmentos']:
                self.assertEqual(
                    segmento['mostrar_texto'],
                    segmento['porcentaje'] >= PORCENTAJE_MINIMO_TEXTO
                )

    def test_sin_otras_si_hay_pocas_categorias(self):

        usuario = crear_usuario('simple')

        crear_cagada(usuario, (2026, 12, 14, 8, 0), 5, 3, categoria=2)

        leyenda = evolucion(
            Cagada.objects.filter(usuario=usuario),
            'semanas',
            hoy=HOY
        )['categorias']['leyenda']

        self.assertEqual(leyenda, [{'indice': 1, 'nombre': 'Rápida'}])

    def test_tarjeta_en_la_pagina(self):

        self.client.force_login(self.usuario)

        respuesta = self.client.get(reverse('analytics'))

        self.assertContains(respuesta, 'evolucion-categorias')
