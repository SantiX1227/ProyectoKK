"""
Tests de las fotos en Cloudinary. No se conectan a internet: la subida
y el borrado se sustituyen por dobles (mock).

Se ejecutan con:
    python manage.py test tests.test_almacenamiento
"""

from io import BytesIO
from unittest.mock import patch

import cloudinary
from django.core.files.base import ContentFile
from django.test import SimpleTestCase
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