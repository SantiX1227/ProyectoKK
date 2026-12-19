from django.urls import path

from . import views


urlpatterns = [
    path(
        '',
        views.salud,
        name='salud'
    ),
]