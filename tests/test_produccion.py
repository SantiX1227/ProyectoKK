"""
Tests de producción: la configuración que se activa en Render y la página
que mantiene la app despierta.

Se ejecutan con:
    python manage.py test tests.test_produccion
"""

import json
import os
import subprocess
import sys

from django.conf import settings
from django.test import SimpleTestCase
from django.urls import reverse


# La configuración se decide al arrancar: se comprueba en otro proceso
MOSTRAR_AJUSTES = '''
import json
from config import settings as s
print(json.dumps({
    'debug': s.DEBUG,
    'hosts': s.ALLOWED_HOSTS,
    'cookies': [
        getattr(s, 'SESSION_COOKIE_SECURE', False),
        getattr(s, 'CSRF_COOKIE_SECURE', False),
    ],
    'bd': s.DATABASES['default'].get('OPTIONS'),
    'estaticos': s.STORAGES['staticfiles']['BACKEND'],
    'fotos': s.STORAGES['default']['BACKEND'],
}))
'''

RENDER = {
    'RENDER': 'true',
    'RENDER_EXTERNAL_HOSTNAME': 'kk-de-prueba.onrender.com',
    'CLOUDINARY_URL': 'cloudinary://123:secreto@nube',
}


def ejecutar(*argumentos, **entorno):

    variables = {
        **os.environ,
        'SECRET_KEY': 'Kq7-clave-solo-para-los-tests-' + 'aB3xYz9' * 5,
        'DEBUG': 'True',
        'ALLOWED_HOSTS': 'localhost',
        'RENDER': '',
        'CLOUDINARY_URL': '',
        **entorno,
    }

    return subprocess.run(
        [sys.executable, *argumentos],
        cwd=settings.BASE_DIR,
        env=variables,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace'
    )


class ConfiguracionTests(SimpleTestCase):

    def ajustes(self, **entorno):

        proceso = ejecutar('-c', MOSTRAR_AJUSTES, **entorno)

        self.assertEqual(proceso.returncode, 0, proceso.stderr)

        return json.loads(proceso.stdout)

    def test_en_render_se_activa_la_de_produccion(self):

        # Aunque alguien ponga DEBUG=True en Render, se queda apagado
        ajustes = self.ajustes(**RENDER)

        self.assertFalse(ajustes['debug'])
        self.assertIn('kk-de-prueba.onrender.com', ajustes['hosts'])
        self.assertEqual(ajustes['cookies'], [True, True])
        self.assertEqual(ajustes['bd'], {'sslmode': 'require'})
        self.assertIn('Manifest', ajustes['estaticos'])
        self.assertIn('FotosCloudinary', ajustes['fotos'])

    def test_en_local_no_cambia_nada(self):

        ajustes = self.ajustes()

        self.assertTrue(ajustes['debug'])
        self.assertEqual(ajustes['hosts'], ['localhost'])
        self.assertEqual(ajustes['cookies'], [False, False])
        self.assertIsNone(ajustes['bd'])
        self.assertNotIn('Manifest', ajustes['estaticos'])
        self.assertIn('FileSystemStorage', ajustes['fotos'])

    def test_la_revision_de_seguridad_de_django_pasa(self):

        proceso = ejecutar(
            'manage.py',
            'check',
            '--deploy',
            '--fail-level',
            'WARNING',
            **RENDER
        )

        self.assertEqual(proceso.returncode, 0, proceso.stderr)


class DespiertaTests(SimpleTestCase):

    # SimpleTestCase falla si la página usa la base de datos

    def test_responde_sin_sesion_ni_base_de_datos(self):

        for metodo in (self.client.get, self.client.head):

            with self.subTest(metodo=metodo.__name__):

                respuesta = metodo(reverse('despierta'))

                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('no-store', respuesta['Cache-Control'])