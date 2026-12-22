from django.apps import AppConfig


class UsuariosConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.usuarios'

    def ready(self):

        # Activa el borrado de las fotos viejas
        from . import signals  # noqa: F401