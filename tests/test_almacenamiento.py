"""
Tests de las fotos en Cloudinary. No se conectan a internet: la subida
y el borrado se sustituyen por dobles (mock).

Se ejecutan con:
    python manage.py test tests.test_almacenamiento
"""

from io import BytesIO
from unittest.mock import patch

import cloudinary
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image

from apps.usuarios.almacenamiento import LADO_MAXIMO, FotosCloudinary


ORIENTACION = 0x0112
FABRICANTE = 0x010F


def crear_foto(ancho, alto, formato='JPEG', modo='RGB', color='#8B4513', exif=None):

    datos = BytesIO()
    opciones = {'exif': exif} if exif else {}

    Image.new(modo, (ancho, alto), color).save(datos, formato, **opciones)

    return ContentFile(datos.getvalue())


class FotosCloudinaryTests(SimpleTestCase):

    def setUp(self):

        self.fotos = FotosCloudinary()

        parche = patch('cloudinary.uploader.upload')
        self.subir = parche.start()
        self.addCleanup(parche.stop)

    def foto_subida(self):

        return Image.open(self.subir.call_args.args[0])

    def test_guarda_con_un_nombre_al_azar(self):

        nombre = self.fotos.save('usuarios/Mi cara.png', crear_foto(10, 10))

        self.assertRegex(nombre, r'^usuarios/[0-9a-f]{32}\.jpg$')
        self.assertEqual(
            f"{self.subir.call_args.kwargs['public_id']}.jpg",
            nombre
        )

    def test_reduce_las_fotos_grandes_y_las_pasa_a_jpg(self):

        self.fotos.save('usuarios/a.jpg', crear_foto(2400, 1200))

        self.assertEqual(self.foto_subida().format, 'JPEG')
        self.assertEqual(self.foto_subida().size, (LADO_MAXIMO, LADO_MAXIMO // 2))

    def test_quita_los_datos_ocultos_y_endereza_la_foto(self):

        exif = Image.Exif()
        exif[ORIENTACION] = 6
        exif[FABRICANTE] = 'Celular'

        self.fotos.save('usuarios/a.jpg', crear_foto(40, 20, exif=exif))

        self.assertEqual(self.foto_subida().size, (20, 40))
        self.assertFalse(self.foto_subida().getexif())

    def test_la_transparencia_queda_en_blanco(self):

        self.fotos.save(
            'usuarios/a.png',
            crear_foto(10, 10, formato='PNG', modo='RGBA', color=(0, 0, 0, 0))
        )

        self.assertEqual(self.foto_subida().getpixel((5, 5)), (255, 255, 255))

    def test_direccion_segura(self):

        anterior = cloudinary.config().cloud_name
        self.addCleanup(cloudinary.config, cloud_name=anterior)
        cloudinary.config(cloud_name='nube-de-prueba')

        direccion = self.fotos.url('usuarios/abc.jpg')

        self.assertTrue(
            direccion.startswith('https://res.cloudinary.com/nube-de-prueba/')
        )
        self.assertTrue(direccion.endswith('/usuarios/abc.jpg'))

    @patch('cloudinary.uploader.destroy')
    def test_borrar(self, destruir):

        self.fotos.delete('usuarios/abc.jpg')

        self.assertEqual(destruir.call_args.args, ('usuarios/abc',))



# =========================================================
# Borrar la foto vieja
# =========================================================

@override_settings(
    STORAGES={
        # En memoria: ni media/ ni Cloudinary
        'default': {
            'BACKEND': 'django.core.files.storage.InMemoryStorage',
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }
)
class FotoViejaTests(TestCase):

    def setUp(self):

        self.usuaria = get_user_model().objects.create_user(
            username='usuaria',
            email='usuaria@example.com',
            password='clave-de-prueba-123'
        )
        self.usuaria.foto.save('vieja.jpg', crear_foto(10, 10))
        self.vieja = self.usuaria.foto.name

    def test_al_cambiarla_se_borra_solo_la_vieja(self):

        with self.captureOnCommitCallbacks(execute=True):
            self.usuaria.foto.save('nueva.jpg', crear_foto(10, 10))

        self.assertFalse(default_storage.exists(self.vieja))
        self.assertTrue(default_storage.exists(self.usuaria.foto.name))

    def test_al_quitarla_se_borra(self):

        self.usuaria.foto = ''

        with self.captureOnCommitCallbacks(execute=True):
            self.usuaria.save()

        self.assertFalse(default_storage.exists(self.vieja))

    def test_al_guardar_otros_datos_se_conserva(self):

        self.usuaria.first_name = 'Ana'

        with self.captureOnCommitCallbacks(execute=True):
            self.usuaria.save()
            self.usuaria.save(update_fields=['last_login'])

        self.assertTrue(default_storage.exists(self.vieja))

    def test_al_eliminar_la_cuenta_se_borra(self):

        with self.captureOnCommitCallbacks(execute=True):
            self.usuaria.delete()

        self.assertFalse(default_storage.exists(self.vieja))

    def test_si_el_borrado_falla_la_cuenta_se_elimina_igual(self):

        with (
            patch.object(default_storage, 'delete', side_effect=OSError),
            self.assertLogs('apps.usuarios.signals', 'ERROR'),
            self.captureOnCommitCallbacks(execute=True)
        ):
            self.usuaria.delete()

        self.assertFalse(get_user_model().objects.exists())