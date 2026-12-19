"""
Tests de la página «Salud» (apps/salud).

Se ejecutan con:
    python manage.py test tests.test_salud    (solo estos)
    python manage.py test                      (todos)

Paso 2: la página existe, pide sesión, sale en la barra y muestra las
referencias de «Lo normal» con los números de referencias.py.
"""

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.salud.referencias import (
    DIAS_SIN_CAGAR_MAXIMO,
    DURACION_MAXIMA_RECOMENDADA,
    FRECUENCIA_MAXIMA_DIA,
    FRECUENCIA_MINIMA_SEMANA,
    FUENTES,
    PORCENTAJE_ROMA,
    TARJETAS_NORMALES,
)


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123'
    )


# El enlace «Salud» de la barra marcado como activo
ENLACE_ACTIVO = re.compile(
    r'href="/salud/"\s+class="navbar-link is-active"'
)


class PaginaSaludTests(TestCase):

    def setUp(self):

        self.usuaria = crear_usuario('ana')
        self.client.force_login(self.usuaria)

    def ver_salud(self):

        return self.client.get(reverse('salud'))

    def test_la_url_es_salud(self):

        self.assertEqual(reverse('salud'), '/salud/')

    def test_sin_sesion_manda_al_login(self):

        self.client.logout()

        self.assertRedirects(
            self.ver_salud(),
            f"{reverse('login')}?next={reverse('salud')}",
            fetch_redirect_response=False
        )

    def test_se_ve_con_sesion(self):

        respuesta = self.ver_salud()

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, 'salud/salud.html')

    def test_el_enlace_de_la_barra_queda_activo(self):

        html = self.ver_salud().content.decode()

        self.assertRegex(html, ENLACE_ACTIVO)

    def test_en_otras_paginas_el_enlace_sale_sin_activar(self):

        respuesta = self.client.get(reverse('historial_cagadas'))

        self.assertContains(respuesta, 'href="/salud/"')
        self.assertNotRegex(respuesta.content.decode(), ENLACE_ACTIVO)

    def test_muestra_el_aviso_de_que_no_es_consejo_medico(self):

        self.assertContains(self.ver_salud(), 'no es consejo médico')

    def test_muestra_todas_las_tarjetas_de_lo_normal(self):

        respuesta = self.ver_salud()

        for tarjeta in TARJETAS_NORMALES:

            with self.subTest(tarjeta=tarjeta['clave']):

                self.assertContains(respuesta, f'id="normal-{tarjeta["clave"]}"')
                self.assertContains(respuesta, tarjeta['valor'])

    def test_los_textos_usan_las_constantes(self):

        textos = {
            tarjeta['clave']: tarjeta['valor'] + ' ' + tarjeta['texto']
            for tarjeta in TARJETAS_NORMALES
        }

        minutos = int(DURACION_MAXIMA_RECOMENDADA.total_seconds() // 60)

        self.assertIn(f'De {FRECUENCIA_MINIMA_SEMANA} a la semana', textos['frecuencia'])
        self.assertIn(f'a {FRECUENCIA_MAXIMA_DIA} al día', textos['frecuencia'])
        self.assertIn(f'máximo {minutos}', textos['duracion'])
        self.assertIn(f'más del {PORCENTAJE_ROMA} %', textos['consistencia'])
        self.assertIn(f'No más de {DIAS_SIN_CAGAR_MAXIMO} seguidos', textos['dias_sin'])

    def test_enlaza_las_fuentes_en_otra_pestana(self):

        respuesta = self.ver_salud()

        for nombre, url in FUENTES:

            with self.subTest(fuente=nombre):

                self.assertContains(
                    respuesta,
                    f'<a href="{url}" target="_blank" rel="noopener noreferrer">'
                )