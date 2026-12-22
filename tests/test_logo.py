"""
Tests del logo: la pestaña del navegador y el acceso directo del celular
apuntan a archivos que existen.

Se ejecutan con:
    python manage.py test tests.test_logo
"""

import json
import re
from pathlib import Path

from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.urls import reverse
from PIL import Image


class LogoTests(SimpleTestCase):

    def test_la_pagina_enlaza_los_iconos(self):

        respuesta = self.client.get(reverse('login'))

        for tipo in ('icon', 'apple-touch-icon', 'manifest'):

            with self.subTest(tipo=tipo):

                enlace = re.search(
                    rf'<link rel="{tipo}"[^>]*href="/static/([^"]+)"',
                    respuesta.content.decode()
                )

                self.assertIsNotNone(enlace)
                self.assertIsNotNone(finders.find(enlace[1]))

    def test_los_iconos_del_manifest_existen_y_miden_lo_que_dicen(self):

        ruta = Path(finders.find('manifest.json'))
        manifest = json.loads(ruta.read_text(encoding='utf-8'))

        for icono in manifest['icons']:

            with self.subTest(icono=icono['src']):

                with Image.open(ruta.parent / icono['src']) as imagen:
                    ancho, alto = imagen.size

                self.assertEqual(f'{ancho}x{alto}', icono['sizes'])
