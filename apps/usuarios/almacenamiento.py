"""
Fotos de perfil en Cloudinary (producción).

Render borra los archivos locales al reiniciarse, así que las fotos se
guardan fuera. Solo se usa si hay CLOUDINARY_URL en el entorno (settings.py);
sin ella, las fotos van a media/ como siempre.
"""

from io import BytesIO
from pathlib import PurePosixPath
from uuid import uuid4

import cloudinary.uploader
from cloudinary.utils import cloudinary_url
from django.core.files.storage import Storage
from PIL import Image, ImageOps


LADO_MAXIMO = 600

# Segundos que se espera a Cloudinary antes de dar error
ESPERA_MAXIMA = 20


def _preparar_foto(archivo):
    """
    La foto en JPG, derecha y de 600 px como máximo. Al crearla de nuevo
    se pierden los datos ocultos del celular (entre ellos, el lugar).
    """

    archivo.seek(0)

    foto = ImageOps.exif_transpose(
        Image.open(archivo)
    ).convert('RGBA')

    foto.thumbnail(
        (LADO_MAXIMO, LADO_MAXIMO)
    )

    # El JPG no tiene transparencia: se pone fondo blanco
    fondo = Image.new('RGB', foto.size, 'white')
    fondo.paste(foto, mask=foto)

    salida = BytesIO()
    fondo.save(salida, 'JPEG', quality=85)
    salida.seek(0)

    return salida


class FotosCloudinary(Storage):

    def _save(self, name, content):

        # Nombre al azar: el original se vería en la dirección de la foto
        carpeta = PurePosixPath(name.replace('\\', '/')).parent
        public_id = str(carpeta / uuid4().hex)

        cloudinary.uploader.upload(
            _preparar_foto(content),
            public_id=public_id,
            timeout=ESPERA_MAXIMA
        )

        return f'{public_id}.jpg'

    def exists(self, name):

        # Los nombres al azar no se repiten
        return False

    def url(self, name):

        direccion, _ = cloudinary_url(
            name,
            secure=True
        )

        return direccion

    def delete(self, name):

        cloudinary.uploader.destroy(
            name.removesuffix('.jpg'),
            invalidate=True,
            timeout=ESPERA_MAXIMA
        )