from django.urls import path
from django.views.generic import TemplateView
from . import views

urlpatterns = [
    path('login/', views.iniciar_sesion, name='login'),
    path('logout/', views.cerrar_sesion, name='logout'),
    path('registro/', views.registrarse, name='registro'),
    path('recuperar/', TemplateView.as_view(template_name='usuarios/password_reset.html'), name='password_reset'),
    path('perfil/', views.perfil, name='perfil'),
    path('perfil/contrasena/', views.cambiar_contrasena, name='cambiar_contrasena'),
    path('perfil/eliminar/', views.eliminar_cuenta, name='eliminar_cuenta'),
]