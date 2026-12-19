"""
Tests de los insights automáticos (apps/analytics/insights.py).

Se ejecutan con:
    python manage.py test tests.test_insights    (solo estos)
    python manage.py test                         (todos)

Reglas que vigilan:
- Con menos de MINIMO_CAGADAS no hay frases, solo cuántas faltan.
- Cada regla solo habla si los dos grupos tienen MINIMO_POR_GRUPO cagadas y la
  diferencia es clara; con datos parejos no sale nada.
- Se elige primero la frase más fuerte de cada familia, como mucho MAXIMO_INSIGHTS.
- Días y horas según la hora de Bogotá; los nombres de lugares se escapan.
- La landing muestra solo el primer insight (enlazado a #insights) y nada
  si todavía no hay ninguno.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.html import strip_tags

from apps.analytics.insights import (
    MAXIMO_INSIGHTS,
    MINIMO_CAGADAS,
    candidatos,
    generar_insights,
    registros_de,
)
from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion


BOGOTA = ZoneInfo('America/Bogota')

# Miércoles; las «últimas 4 semanas» empiezan el 19 de noviembre
HOY = date(2026, 12, 16)


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123',
    )


def crear_ubicacion(usuario, nombre):

    return Ubicacion.objects.create(
        usuario=usuario,
        nombre=nombre,
        tipo='Casa',
        latitud='4.711000',
        longitud='-74.072100',
    )


def crear_cagada(usuario, inicio, minutos, nota=3, categoria=1, ubicacion=None):
    """`inicio` es una tupla (año, mes, día, hora, minuto) en hora de Bogotá."""

    hora_inicio = datetime(*inicio, tzinfo=BOGOTA)

    return Cagada.objects.create(
        usuario=usuario,
        ubicacion=ubicacion,
        hora_inicio_cagada=hora_inicio,
        hora_final_cagada=hora_inicio + timedelta(minutes=minutos),
        calificacion=nota,
        categorizacion=categoria,
        color='#8B4513',
    )


def textos(lista):
    """{clave: texto sin etiquetas} de una lista de insights."""

    return {
        insight['clave']: strip_tags(insight['texto'])
        for insight in lista
    }


class PatronesTests(TestCase):
    """
    Lunes 2, 9, 16 y 23 nov, 15:00 · 10 min · nota 4 · Normal · Casa
    Sáb 7 nov 15:30 y dom 8 nov 16:00 · 30 min · nota 2 · Explosiva · Oficina
    Mié 9 y jue 10 dic, 09:00 · 5 min · nota 5 · Normal · Casa
    """

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('patrones')

        casa = crear_ubicacion(cls.usuario, 'Casa')
        oficina = crear_ubicacion(cls.usuario, 'Oficina')

        for dia in (2, 9, 16, 23):
            crear_cagada(cls.usuario, (2026, 11, dia, 15, 0), 10, 4, 1, casa)

        crear_cagada(cls.usuario, (2026, 11, 7, 15, 30), 30, 2, 6, oficina)
        crear_cagada(cls.usuario, (2026, 11, 8, 16, 0), 30, 2, 6, oficina)

        crear_cagada(cls.usuario, (2026, 12, 9, 9, 0), 5, 5, 1, casa)
        crear_cagada(cls.usuario, (2026, 12, 10, 9, 0), 5, 5, 1, casa)

    def setUp(self):

        cagadas = Cagada.objects.filter(usuario=self.usuario)

        self.todos = textos(candidatos(registros_de(cagadas), HOY))
        self.elegidos = generar_insights(cagadas, hoy=HOY)

    def test_dia_fuerte(self):

        # 4 lunes frente a 4 cagadas repartidas en 6 días (0,67 de media)
        self.assertEqual(
            self.todos['dia_fuerte'],
            'Los lunes registras un 500 % más que el promedio del resto de días.'
        )

    def test_franja(self):

        self.assertEqual(
            self.todos['franja'],
            'Tu franja más habitual es entre las 15:00 y las 17:00: '
            'ahí cae el 75 % de tus cagadas.'
        )

    def test_fin_de_semana(self):

        # 30 min frente a 8 min 20 s
        self.assertEqual(
            self.todos['fin_de_semana'],
            'Los fines de semana tardas un 260 % más que entre semana.'
        )

    def test_tendencia(self):

        # Últimas 4 semanas: 10, 5 y 5 min (nota 4,7) · antes: 18 min de media (nota 3,2)
        self.assertEqual(
            self.todos['tendencia_duracion'],
            'En las últimas 4 semanas tardas un 63 % menos que antes.'
        )
        self.assertEqual(
            self.todos['tendencia_nota'],
            'Tu nota de las últimas 4 semanas (4,7) es 1,5 puntos más alta que antes.'
        )

    def test_lugares(self):

        self.assertEqual(
            self.todos['lugar_duracion'],
            'En «Oficina» tardas un 260 % más que en el resto de sitios.'
        )
        self.assertEqual(
            self.todos['lugar_nota'],
            'Tu mejor nota la sacas en «Casa»: 4,3 de media, 2,3 más que en el resto.'
        )

    def test_categorias(self):

        # Normal y Explosiva se alejan lo mismo en nota: gana la de menor número
        self.assertEqual(
            self.todos['categoria_nota'],
            'Las de categoría «Normal» son las que mejor calificas: 4,3 de media.'
        )
        self.assertEqual(
            self.todos['categoria_duracion'],
            'Las de categoría «Explosiva» duran un 260 % más que el resto.'
        )

    def test_eleccion_una_por_familia(self):

        self.assertEqual(self.elegidos['faltan'], 0)
        self.assertEqual(
            [insight['clave'] for insight in self.elegidos['insights']],
            ['tendencia_duracion', 'dia_fuerte', 'lugar_duracion', 'categoria_duracion']
        )
        self.assertLessEqual(len(self.elegidos['insights']), MAXIMO_INSIGHTS)


class PocosDatosTests(TestCase):

    def test_menos_del_minimo_solo_dice_cuantas_faltan(self):

        usuario = crear_usuario('poquito')

        for dia in (7, 8):
            crear_cagada(usuario, (2026, 12, dia, 8, 0), 5)

        resultado = generar_insights(
            Cagada.objects.filter(usuario=usuario),
            hoy=HOY
        )

        self.assertEqual(resultado['insights'], [])
        self.assertEqual(resultado['faltan'], MINIMO_CAGADAS - 2)

    def test_datos_parejos_no_dan_frases(self):

        usuario = crear_usuario('parejo')

        # Lunes a sábado, cada una a una hora distinta, todo igual
        for dia, hora in zip(range(7, 13), (8, 11, 14, 17, 20, 23)):
            crear_cagada(usuario, (2026, 12, dia, hora, 0), 5)

        resultado = generar_insights(
            Cagada.objects.filter(usuario=usuario),
            hoy=HOY
        )

        self.assertEqual(resultado, {'insights': [], 'faltan': 0})

    def test_sin_cagadas(self):

        self.assertEqual(candidatos([], HOY), [])


class DetallesTests(TestCase):

    def test_franja_que_cruza_la_medianoche(self):

        usuario = crear_usuario('trasnochador')

        for dia in (1, 2, 3):
            crear_cagada(usuario, (2026, 12, dia, 23, 10), 5)

        for dia in (4, 5):
            crear_cagada(usuario, (2026, 12, dia, 0, 20), 5)

        todos = textos(candidatos(
            registros_de(Cagada.objects.filter(usuario=usuario)),
            HOY
        ))

        self.assertIn('entre las 23:00 y las 01:00', todos['franja'])
        self.assertIn('100 %', todos['franja'])

    def test_nombre_del_lugar_escapado(self):

        usuario = crear_usuario('travieso')

        raro = crear_ubicacion(usuario, '<b>Baño</b>')
        normal = crear_ubicacion(usuario, 'Normal')

        for dia in (1, 2):
            crear_cagada(usuario, (2026, 12, dia, 8, 0), 30, ubicacion=raro)

        for dia in (3, 4, 5):
            crear_cagada(usuario, (2026, 12, dia, 8, 0), 5, ubicacion=normal)

        lista = candidatos(
            registros_de(Cagada.objects.filter(usuario=usuario)),
            HOY
        )

        texto = next(i['texto'] for i in lista if i['clave'] == 'lugar_duracion')

        self.assertIn('&lt;b&gt;Baño&lt;/b&gt;', texto)
        self.assertNotIn('<b>Baño', texto)

    def test_el_dia_usa_la_hora_de_bogota(self):

        usuario = crear_usuario('nocturno')

        # Domingo 23:30 en Bogotá (ya es lunes en UTC), tres veces
        for dia in (8, 15, 22):
            crear_cagada(usuario, (2026, 11, dia, 23, 30), 5)

        crear_cagada(usuario, (2026, 11, 3, 8, 0), 5)
        crear_cagada(usuario, (2026, 11, 4, 8, 0), 5)

        todos = textos(candidatos(
            registros_de(Cagada.objects.filter(usuario=usuario)),
            HOY
        ))

        self.assertTrue(todos['dia_fuerte'].startswith('Los domingos'))


class InsightsVistaTests(TestCase):

    def setUp(self):

        self.usuario = crear_usuario('vista_insights')
        self.client.force_login(self.usuario)

    def test_aviso_con_pocas_cagadas(self):

        crear_cagada(self.usuario, (2026, 12, 7, 8, 0), 5)

        respuesta = self.client.get(reverse('analytics'))

        self.assertContains(respuesta, 'Lo que dicen tus datos')
        self.assertContains(respuesta, 'Registra 4 cagadas más')

    def test_frases_en_la_pagina(self):

        for dia in (2, 9, 16, 23, 30):
            crear_cagada(self.usuario, (2026, 11, dia, 15, 0), 10)

        crear_cagada(self.usuario, (2026, 11, 5, 9, 0), 10)

        respuesta = self.client.get(reverse('analytics'))

        self.assertContains(respuesta, 'class="insights-lista"')
        self.assertContains(respuesta, 'Los <strong>lunes</strong>', html=False)


class InsightLandingTests(TestCase):

    def setUp(self):

        self.usuario = crear_usuario('landing_insights')
        self.client.force_login(self.usuario)

    def test_sin_insights_no_aparece(self):

        crear_cagada(self.usuario, (2026, 12, 7, 8, 0), 5)

        respuesta = self.client.get(reverse('home'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertIsNone(respuesta.context['insight'])
        self.assertNotContains(respuesta, 'insight-landing')

    def test_muestra_el_primero_con_enlace(self):

        for dia in (2, 9, 16, 23, 30):
            crear_cagada(self.usuario, (2026, 11, dia, 15, 0), 10)

        crear_cagada(self.usuario, (2026, 11, 5, 9, 0), 10)

        respuesta = self.client.get(reverse('home'))

        primero = generar_insights(
            Cagada.objects.filter(usuario=self.usuario)
        )['insights'][0]

        self.assertEqual(respuesta.context['insight']['clave'], primero['clave'])
        self.assertContains(respuesta, 'id="insight-landing"')
        self.assertContains(respuesta, reverse('analytics') + '#insights')
        self.assertContains(respuesta, primero['texto'], html=False)

        # Solo una frase en la landing
        self.assertContains(respuesta, 'class="insight-landing-frase"', count=1)

    def test_la_tarjeta_de_la_analitica_tiene_el_ancla(self):

        crear_cagada(self.usuario, (2026, 12, 7, 8, 0), 5)

        respuesta = self.client.get(reverse('analytics'))

        self.assertContains(respuesta, 'id="insights"')
