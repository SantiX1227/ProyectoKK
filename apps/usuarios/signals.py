"""
Borra la foto de perfil vieja cuando se cambia, se quita o se elimina
la cuenta (también desde el admin): Django no lo hace solo.
"""

import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .models import Usuario


logger = logging.getLogger(__name__)


def _borrar_foto(nombre):

    almacen = Usuario._meta.get_field('foto').storage

    def borrar():

        # Si Cloudinary falla, la foto sobra, pero la cuenta
        # ya se guardó o se eliminó: no se muestra un error
        try:
            almacen.delete(nombre)

        except Exception:
            logger.exception('No se pudo borrar la foto %s', nombre)

    # Solo cuando el cambio ya es definitivo en la base de datos
    transaction.on_commit(borrar)


@receiver(pre_save, sender=Usuario)
def recordar_foto_anterior(sender, instance, update_fields=None, **kwargs):

    instance._foto_anterior = None

    # Iniciar sesión solo guarda last_login: la foto no cambia
    if update_fields is not None and 'foto' not in update_fields:
        return

    if instance.pk:
        instance._foto_anterior = (
            Usuario.objects
            .filter(pk=instance.pk)
            .values_list('foto', flat=True)
            .first()
        )


@receiver(post_save, sender=Usuario)
def borrar_foto_reemplazada(sender, instance, **kwargs):

    anterior = instance._foto_anterior

    if anterior and anterior != instance.foto.name:
        _borrar_foto(anterior)


@receiver(post_delete, sender=Usuario)
def borrar_foto_de_cuenta_eliminada(sender, instance, **kwargs):

    if instance.foto:
        _borrar_foto(instance.foto.name)