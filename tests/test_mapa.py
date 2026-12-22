"""
Tests del mapa: Leaflet se sirve desde el propio proyecto
(static/vendor/), sin depender de un CDN.

Se ejecutan con:
    python manage.py test tests.test_mapa
"""

import re

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from apps.ubicaciones.models import Ubicacion


class LibreriasDelMapaTests(TestCase):

    def setUp(self):

        usuaria = get_user_model().objects.create_user(
            username='usuaria',
            email='usuaria@example.com',
            password='clave-de-prueba-123'
        )

        # Sin ubicaciones, la página no carga el mapa
        Ubicacion.objects.create(
            usuario=usuaria,
            nombre='Mi baño',
            tipo='Casa',
            latitud=4.65,
            longitud=-74.05,
        )

        self.client.force_login(usuaria)

    def test_las_librerias_salen_del_proyecto(self):

        respuesta = self.client.get(reverse('mapa_ubicaciones'))

        self.assertNotContains(respuesta, 'unpkg.com')

        librerias = re.findall(
            r'vendor/[\w./-]+?\.(?:css|js)\b',
            respuesta.content.decode()
        )

        self.assertEqual(len(librerias), 4)

        for ruta in librerias:

            with self.subTest(ruta=ruta):
                self.assertIsNotNone(finders.find(ruta))