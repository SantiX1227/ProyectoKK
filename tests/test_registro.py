"""
Tests de registrar y editar cagadas: validaciones del formulario y la
marca de la animación «racha encendida».

Se ejecutan con:
    python manage.py test tests.test_registro    (solo estos)
    python manage.py test                         (todos)

Las horas las manda el cronómetro (JavaScript) y se pueden falsear: por eso
CagadaForm.clean() pone límites (cagadas/forms.py) que estos tests vigilan.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.forms import (
    ANTIGUEDAD_MAXIMA,
    DURACION_MAXIMA,
    TOLERANCIA_RELOJ,
)
from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123'
    )


def crear_ubicacion(usuario, nombre):

    return Ubicacion.objects.create(
        usuario=usuario,
        nombre=nombre,
        tipo='Casa',
    )


class RegistroTestCase(TestCase):
    """Base: una usuaria con sesión iniciada y datos válidos para registrar."""

    @classmethod
    def setUpTestData(cls):

        cls.usuaria = crear_usuario('usuaria')
        cls.otra = crear_usuario('otra')

    def setUp(self):

        self.client.force_login(self.usuaria)

    def datos(self, inicio=None, final=None, **cambios):
        """Datos de una cagada válida: 5 minutos que terminaron hace 1 minuto."""

        ahora = timezone.now()

        final = final or ahora - timedelta(minutes=1)
        inicio = inicio or final - timedelta(minutes=5)

        datos = {
            'hora_inicio_cagada': inicio.isoformat(),
            'hora_final_cagada': final.isoformat(),
            'calificacion': '4.5',
            'categorizacion': '1',
            'color': '#8B4513',
            'observaciones': 'Todo en orden',
        }

        datos.update(cambios)

        return datos

    def registrar(self, **kwargs):

        return self.client.post(
            reverse('registrar_cagada'),
            self.datos(**kwargs)
        )

    def errores(self, respuesta):
        """Todos los mensajes de error del formulario, en una lista."""

        return [
            mensaje
            for mensajes in respuesta.context['form'].errors.values()
            for mensaje in mensajes
        ]

    def assertRechazada(self, respuesta, mensaje=None):

        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Cagada.objects.exists())

        if mensaje:
            self.assertIn(mensaje, self.errores(respuesta))


# =========================================================
# Registro válido
# =========================================================

class RegistroValidoTests(RegistroTestCase):

    def test_registra_la_cagada_y_vuelve_al_inicio(self):

        respuesta = self.registrar()

        self.assertRedirects(
            respuesta,
            reverse('home'),
            fetch_redirect_response=False
        )

        cagada = Cagada.objects.get()

        self.assertEqual(cagada.usuario, self.usuaria)
        self.assertEqual(cagada.duracion, timedelta(minutes=5))
        self.assertEqual(cagada.observaciones, 'Todo en orden')
        self.assertFalse(cagada.visible_para_otros)

    def test_muestra_el_aviso_de_registrada(self):

        respuesta = self.registrar()

        respuesta = self.client.get(respuesta.url)

        self.assertContains(respuesta, 'Tu cagada quedó registrada.')

    def test_siempre_queda_a_nombre_de_quien_la_registra(self):

        # Aunque se cuele un campo "usuario" en el POST, se ignora
        self.registrar(usuario=self.otra.id)

        self.assertEqual(Cagada.objects.get().usuario, self.usuaria)

    def test_con_ubicacion_propia(self):

        propia = crear_ubicacion(self.usuaria, 'Mi baño')

        self.registrar(ubicacion=propia.id)

        self.assertEqual(Cagada.objects.get().ubicacion, propia)

    def test_un_reloj_un_poco_adelantado_se_acepta(self):

        final = timezone.now() + TOLERANCIA_RELOJ - timedelta(seconds=30)

        self.registrar(final=final)

        self.assertEqual(Cagada.objects.count(), 1)


# =========================================================
# Horas falseadas o imposibles
# =========================================================

class RegistroHorasTests(RegistroTestCase):

    def test_sin_iniciar_el_cronometro(self):

        datos = self.datos()
        datos['hora_inicio_cagada'] = ''

        respuesta = self.client.post(reverse('registrar_cagada'), datos)

        self.assertRechazada(
            respuesta,
            'Debes iniciar la cagada antes de registrarla.'
        )

    def test_sin_terminar_el_cronometro(self):

        datos = self.datos()
        datos['hora_final_cagada'] = ''

        respuesta = self.client.post(reverse('registrar_cagada'), datos)

        self.assertRechazada(
            respuesta,
            'Debes terminar la cagada antes de registrarla.'
        )

    def test_la_final_antes_que_el_inicio(self):

        final = timezone.now() - timedelta(minutes=10)

        respuesta = self.registrar(
            inicio=final + timedelta(minutes=1),
            final=final
        )

        self.assertRechazada(
            respuesta,
            'La hora final debe ser posterior a la hora de inicio.'
        )

    def test_hora_final_en_el_futuro(self):

        final = timezone.now() + TOLERANCIA_RELOJ + timedelta(minutes=5)

        respuesta = self.registrar(final=final)

        self.assertRechazada(
            respuesta,
            'La hora final no puede estar en el futuro.'
        )

    def test_mas_de_dos_horas(self):

        final = timezone.now() - timedelta(minutes=1)

        respuesta = self.registrar(
            inicio=final - DURACION_MAXIMA - timedelta(minutes=1),
            final=final
        )

        self.assertRechazada(
            respuesta,
            'La duración no puede superar las 2 horas.'
        )

    def test_registrada_demasiado_tarde(self):

        final = timezone.now() - ANTIGUEDAD_MAXIMA - timedelta(minutes=5)

        respuesta = self.registrar(final=final)

        self.assertRechazada(respuesta)
        self.assertTrue(
            any(
                'terminó hace demasiado tiempo' in error
                for error in self.errores(respuesta)
            )
        )


# =========================================================
# Otros campos
# =========================================================

class RegistroCamposTests(RegistroTestCase):

    def test_calificacion_fuera_de_0_a_5(self):

        for calificacion in ('5.1', '-1'):

            with self.subTest(calificacion=calificacion):

                respuesta = self.registrar(calificacion=calificacion)

                self.assertRechazada(respuesta)
                self.assertIn('calificacion', respuesta.context['form'].errors)

    def test_color_con_formato_invalido(self):

        # El color acaba en un style= del feed: solo se acepta #RRGGBB
        for color in ('rojo', '#12345G', '#fff'):

            with self.subTest(color=color):

                respuesta = self.registrar(color=color)

                self.assertRechazada(
                    respuesta,
                    'El color debe tener el formato #RRGGBB.'
                )

    def test_color_con_css_inyectado(self):

        # Más largo que 7 caracteres: lo frena antes el max_length
        respuesta = self.registrar(color='#000000;background:url(x)')

        self.assertRechazada(respuesta)
        self.assertIn('color', respuesta.context['form'].errors)

    def test_consistencia_se_guarda(self):

        self.registrar(consistencia=str(Cagada.NORMAL))

        self.assertEqual(Cagada.objects.get().consistencia, Cagada.NORMAL)

    def test_consistencia_es_opcional(self):

        self.registrar()

        self.assertIsNone(Cagada.objects.get().consistencia)

    def test_consistencia_no_valida(self):

        for valor in ('0', '5', 'abc'):

            with self.subTest(valor=valor):

                respuesta = self.registrar(consistencia=valor)

                self.assertRechazada(respuesta)
                self.assertIn('consistencia', respuesta.context['form'].errors)

    def test_el_formulario_muestra_las_opciones_de_consistencia(self):

        respuesta = self.client.get(reverse('registrar_cagada'))

        for _, nombre in Cagada.CONSISTENCIAS:
            self.assertContains(respuesta, nombre)

        self.assertContains(respuesta, 'No me fijé')

    def test_no_se_puede_usar_una_ubicacion_ajena(self):

        ajena = crear_ubicacion(self.otra, 'Baño de otra')

        respuesta = self.registrar(ubicacion=ajena.id)

        self.assertRechazada(respuesta)
        self.assertIn('ubicacion', respuesta.context['form'].errors)


# =========================================================
# Editar: las horas no se tocan y se valida igual
# =========================================================

class EditarCagadaTests(RegistroTestCase):

    def setUp(self):

        super().setUp()

        self.registrar()
        self.cagada = Cagada.objects.get()

    def editar(self, **cambios):

        datos = {
            'calificacion': '2',
            'categorizacion': '3',
            'color': '#000000',
            'observaciones': 'Editada',
        }

        datos.update(cambios)

        return self.client.post(
            reverse('editar_cagada', args=[self.cagada.id]),
            datos
        )

    def test_edita_los_campos_pero_no_las_horas(self):

        inicio_original = self.cagada.hora_inicio_cagada

        respuesta = self.editar(
            hora_inicio_cagada=(timezone.now() - timedelta(days=3)).isoformat()
        )

        self.assertRedirects(
            respuesta,
            reverse('detalle_cagada', args=[self.cagada.id]),
            fetch_redirect_response=False
        )

        self.cagada.refresh_from_db()

        self.assertEqual(self.cagada.observaciones, 'Editada')
        self.assertEqual(self.cagada.categorizacion, 3)
        self.assertEqual(self.cagada.hora_inicio_cagada, inicio_original)

    def test_al_editar_se_puede_poner_y_quitar_la_consistencia(self):

        self.editar(consistencia=str(Cagada.DURA))
        self.cagada.refresh_from_db()
        self.assertEqual(self.cagada.consistencia, Cagada.DURA)

        self.editar(consistencia='')
        self.cagada.refresh_from_db()
        self.assertIsNone(self.cagada.consistencia)

    def test_el_detalle_muestra_la_consistencia(self):

        detalle = reverse('detalle_cagada', args=[self.cagada.id])

        self.assertContains(self.client.get(detalle), 'Sin indicar')

        self.editar(consistencia=str(Cagada.BLANDA))

        self.assertContains(self.client.get(detalle), 'Blanda')

    def test_al_editar_tampoco_vale_una_ubicacion_ajena(self):

        ajena = crear_ubicacion(self.otra, 'Baño de otra')

        respuesta = self.editar(ubicacion=ajena.id)

        self.assertIn('ubicacion', respuesta.context['form'].errors)

        self.cagada.refresh_from_db()
        self.assertIsNone(self.cagada.ubicacion)

    def test_al_editar_tambien_se_valida_el_color(self):

        respuesta = self.editar(color='azul')

        self.assertIn('color', respuesta.context['form'].errors)

        self.cagada.refresh_from_db()
        self.assertEqual(self.cagada.color, '#8B4513')


# =========================================================
# Marca de la animación «racha encendida»
# =========================================================

class AnimacionRachaTests(RegistroTestCase):

    def ver_inicio(self):

        return self.client.get(reverse('home'))

    def test_la_primera_del_dia_enciende_la_racha_una_sola_vez(self):

        self.registrar()

        self.assertTrue(self.client.session.get('racha_encendida'))

        # El inicio la muestra...
        self.assertContains(self.ver_inicio(), 'id="racha-celebracion"')

        # ...y al recargar ya no
        self.assertNotIn('racha_encendida', self.client.session)
        self.assertNotContains(self.ver_inicio(), 'id="racha-celebracion"')

    def test_la_segunda_del_dia_no_repite_la_animacion(self):

        self.registrar()
        self.ver_inicio()

        self.registrar(
            final=timezone.now() - timedelta(seconds=30)
        )

        self.assertNotIn('racha_encendida', self.client.session)
        self.assertNotContains(self.ver_inicio(), 'id="racha-celebracion"')

    def test_un_registro_invalido_no_deja_la_marca(self):

        self.registrar(color='rojo')

        self.assertNotIn('racha_encendida', self.client.session)

    def test_sin_registrar_el_inicio_no_muestra_la_animacion(self):

        respuesta = self.ver_inicio()

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'id="racha-celebracion"')
