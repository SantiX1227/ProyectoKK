from django.urls import path
from . import views

urlpatterns = [
    path('registrar/', views.registrar_cagada, name='registrar_cagada'),
    path('historial/', views.historial_cagadas, name='historial_cagadas'),
    path('detalle/<int:id>/', views.detalle_cagada, name='detalle_cagada'),
    path('editar/<int:id>/', views.editar_cagada, name='editar_cagada'),
    path('eliminar/<int:id>/', views.eliminar_cagada, name='eliminar_cagada'),
    path('favorita/<int:id>/', views.marcar_favorita, name='marcar_favorita'),
    path('cronometro/iniciar/', views.cronometro_iniciar, name='cronometro_iniciar'),
    path('cronometro/terminar/', views.cronometro_terminar, name='cronometro_terminar'),
    path('cronometro/reiniciar/', views.cronometro_reiniciar, name='cronometro_reiniciar'),
]