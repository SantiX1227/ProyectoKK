"""
Tests del historial de cagadas: orden y filtros.

Se ejecutan con:
    python manage.py test tests.test_historial    (solo estos)
    python manage.py test                          (todos)

Reglas que vigilan:
- Por defecto, las más recientes primero.
- ?orden= cambia el orden (antiguas, más largas, mejor nota).
- Un valor desconocido vuelve al orden por defecto sin error.
- El selector marca el orden elegido.
- Solo aparecen las cagadas propias.
- Filtros: buscar (observaciones o lugar), categoría, familia de color y
  visibilidad; se combinan entre sí y con el orden.
- Un filtro no válido se ignora; sin resultados se sigue viendo el formulario.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.colores import FAMILIAS_COLOR, familia_color
from apps.cagadas.models import Cagada
from apps.ubicaciones.models import Ubicacion
from apps.cagadas.views import (
    ORDEN_HISTORIAL_POR_DEFECTO,
    ORDENES_HISTORIAL
)


CLAVE = 'clave-de-prueba-123'


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password=CLAVE
    )


def crear_cagada(
    usuario,
    horas_atras,
    minutos=5,
    calificacion=3,
    color='#8B4513',
    categoria=1,
    observaciones='',
    visible=False,
    ubicacion=None
):

    inicio = timezone.now() - timedelta(hours=horas_atras)

    return Cagada.objects.create(
        usuario=usuario,
        ubicacion=ubicacion,
        hora_inicio_cagada=inicio,
        hora_final_cagada=inicio + timedelta(minutes=minutos),
        calificacion=calificacion,
        color=color,
        categorizacion=categoria,
        observaciones=observaciones,
        visible_para_otros=visible,
    )


class OrdenHistorialTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('ordenado')

        # vieja: la más antigua, la más larga, nota media
        # media: duración corta, la mejor nota
        # nueva: la más reciente, duración media, la peor nota
        cls.vieja = crear_cagada(cls.usuario, horas_atras=30, minutos=20, calificacion=3)
        cls.media = crear_cagada(cls.usuario, horas_atras=10, minutos=3, calificacion=5)
        cls.nueva = crear_cagada(cls.usuario, horas_atras=1, minutos=8, calificacion=1)

        # Una cagada ajena nunca debe salir
        cls.ajena = crear_cagada(crear_usuario('otro'), horas_atras=2, minutos=5, calificacion=4)

    def setUp(self):

        self.client.force_login(self.usuario)

    def ids_con_orden(self, orden=None):

        datos = {'orden': orden} if orden is not None else {}

        respuesta = self.client.get(
            reverse('historial_cagadas'),
            datos
        )

        self.assertEqual(respuesta.status_code, 200)

        return respuesta, [c.id for c in respuesta.context['cagadas']]

    def test_por_defecto_las_mas_recientes_primero(self):

        respuesta, ids = self.ids_con_orden()

        self.assertEqual(ids, [self.nueva.id, self.media.id, self.vieja.id])
        self.assertEqual(respuesta.context['orden'], ORDEN_HISTORIAL_POR_DEFECTO)

    def test_antiguas_primero(self):

        _, ids = self.ids_con_orden('antiguas')

        self.assertEqual(ids, [self.vieja.id, self.media.id, self.nueva.id])

    def test_mas_largas_primero(self):

        _, ids = self.ids_con_orden('largas')

        self.assertEqual(ids, [self.vieja.id, self.nueva.id, self.media.id])

    def test_mejor_nota_primero(self):

        _, ids = self.ids_con_orden('mejor_nota')

        self.assertEqual(ids, [self.media.id, self.vieja.id, self.nueva.id])

    def test_empate_desempata_con_la_mas_reciente(self):

        empate = crear_cagada(self.usuario, horas_atras=5, minutos=6, calificacion=5)

        _, ids = self.ids_con_orden('mejor_nota')

        # empate (hace 5 h) y media (hace 10 h) tienen un 5: primero la más reciente
        self.assertEqual(ids[:2], [empate.id, self.media.id])

    def test_orden_desconocido_vuelve_al_por_defecto(self):

        respuesta, ids = self.ids_con_orden('no-existe')

        self.assertEqual(ids, [self.nueva.id, self.media.id, self.vieja.id])
        self.assertEqual(respuesta.context['orden'], ORDEN_HISTORIAL_POR_DEFECTO)

    def test_todas_las_opciones_responden(self):

        for orden in ORDENES_HISTORIAL:

            with self.subTest(orden=orden):

                _, ids = self.ids_con_orden(orden)

                self.assertEqual(len(ids), 3)

    def test_no_aparecen_cagadas_ajenas(self):

        for orden in ORDENES_HISTORIAL:

            with self.subTest(orden=orden):

                _, ids = self.ids_con_orden(orden)

                self.assertNotIn(self.ajena.id, ids)

    def test_el_selector_marca_el_orden_elegido(self):

        respuesta, _ = self.ids_con_orden('largas')

        self.assertContains(respuesta, '<option value="largas" selected>', html=False)
        self.assertNotContains(respuesta, '<option value="recientes" selected>', html=False)

    def test_sin_cagadas_no_muestra_el_selector(self):

        self.client.force_login(crear_usuario('nuevo'))

        respuesta = self.client.get(reverse('historial_cagadas'))

        self.assertNotContains(respuesta, 'name="orden"')


class FamiliaColorTests(TestCase):

    def test_colores_tipicos(self):

        casos = {
            '#8B4513': 'marron',   # marrón silla de montar
            '#663105': 'marron',
            '#703e3e': 'marron',   # rojo apagado → marrón rojizo
            '#e84a4a': 'rojo',
            '#d9a21b': 'amarillo',
            '#f5e050': 'amarillo',
            '#556b2f': 'verde',
            '#666803': 'verde',    # oliva oscuro
            '#1e1a17': 'negro',
            '#444444': 'negro',
            '#c8c8c8': 'claro',
            '#3050c0': 'otro',
        }

        for hexa, familia in casos.items():

            with self.subTest(color=hexa):

                self.assertEqual(familia_color(hexa), familia)

    def test_las_muestras_caen_en_su_propia_familia(self):

        for valor, (_, muestra) in FAMILIAS_COLOR.items():

            with self.subTest(familia=valor):

                self.assertEqual(familia_color(muestra), valor)

    def test_color_no_valido(self):

        self.assertIsNone(familia_color('rojo'))
        self.assertIsNone(familia_color(None))


class FiltrosHistorialTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('filtrador')

        cls.casa = Ubicacion.objects.create(
            usuario=cls.usuario,
            nombre='Baño de la oficina',
            tipo='Trabajo',
            latitud='4.711000',
            longitud='-74.072100',
        )

        cls.marron = crear_cagada(
            cls.usuario,
            horas_atras=1,
            color='#663105',
            categoria=1,
            observaciones='Después del café',
            visible=True,
        )
        cls.verde = crear_cagada(
            cls.usuario,
            horas_atras=2,
            color='#556b2f',
            categoria=6,
            observaciones='Mucha espinaca',
            ubicacion=cls.casa,
        )
        cls.roja = crear_cagada(
            cls.usuario,
            horas_atras=3,
            color='#e84a4a',
            categoria=6,
            observaciones='CAFÉ y remolacha',
            visible=True,
        )

        cls.ajena = crear_cagada(
            crear_usuario('vecino'),
            horas_atras=1,
            color='#663105',
            observaciones='café',
            visible=True,
        )

    def setUp(self):

        self.client.force_login(self.usuario)

    def filtrar(self, **datos):

        respuesta = self.client.get(
            reverse('historial_cagadas'),
            datos
        )

        self.assertEqual(respuesta.status_code, 200)

        return respuesta, [c.id for c in respuesta.context['cagadas']]

    def test_sin_filtros_salen_todas(self):

        respuesta, ids = self.filtrar()

        self.assertEqual(ids, [self.marron.id, self.verde.id, self.roja.id])
        self.assertEqual(respuesta.context['filtros_activos'], 0)

    def test_buscar_en_observaciones_sin_distinguir_mayusculas(self):

        _, ids = self.filtrar(buscar='café')

        self.assertEqual(ids, [self.marron.id, self.roja.id])

    def test_buscar_por_nombre_del_lugar(self):

        _, ids = self.filtrar(buscar='oficina')

        self.assertEqual(ids, [self.verde.id])

    def test_categoria(self):

        _, ids = self.filtrar(categoria='6')

        self.assertEqual(ids, [self.verde.id, self.roja.id])

    def test_familia_de_color(self):

        _, ids = self.filtrar(color='verde')

        self.assertEqual(ids, [self.verde.id])

    def test_visibilidad(self):

        _, publicas = self.filtrar(visibilidad='publicas')
        _, privadas = self.filtrar(visibilidad='privadas')

        self.assertEqual(publicas, [self.marron.id, self.roja.id])
        self.assertEqual(privadas, [self.verde.id])

    def test_filtros_combinados_con_el_orden(self):

        respuesta, ids = self.filtrar(
            categoria='6',
            visibilidad='publicas',
            orden='antiguas',
        )

        self.assertEqual(ids, [self.roja.id])
        self.assertEqual(respuesta.context['filtros_activos'], 2)

        _, ids = self.filtrar(categoria='6', orden='antiguas')

        self.assertEqual(ids, [self.roja.id, self.verde.id])

    def test_filtro_no_valido_se_ignora(self):

        respuesta, ids = self.filtrar(
            categoria='99',
            color='fucsia',
            visibilidad='todas-y-mas',
            buscar='café',
        )

        # Solo cuenta el filtro válido (buscar)
        self.assertEqual(ids, [self.marron.id, self.roja.id])
        self.assertEqual(respuesta.context['filtros_activos'], 1)

    def test_nunca_salen_cagadas_ajenas(self):

        _, ids = self.filtrar(buscar='café', color='marron', visibilidad='publicas')

        self.assertEqual(ids, [self.marron.id])

    def test_sin_resultados_se_ve_el_formulario_y_quitar_filtros(self):

        respuesta, ids = self.filtrar(buscar='no-existe', orden='largas')

        self.assertEqual(ids, [])
        self.assertContains(respuesta, 'Nada con esos filtros')
        self.assertContains(respuesta, 'name="buscar"')
        self.assertContains(respuesta, '?orden=largas')

    def test_el_formulario_conserva_los_valores(self):

        respuesta, _ = self.filtrar(buscar='café', color='verde')

        self.assertContains(respuesta, 'value="café"')
        self.assertContains(respuesta, '<option value="verde" selected>', html=False)
        self.assertContains(respuesta, '<details class="card historial-filtros" open>', html=False)

    def test_contador_del_subtitulo(self):

        respuesta, _ = self.filtrar(categoria='6')

        self.assertContains(respuesta, '2 de 3')


class FavoritasTests(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.usuario = crear_usuario('estrellas')
        cls.otro = crear_usuario('ajeno')

        cls.normal = crear_cagada(cls.usuario, horas_atras=1)
        cls.favorita = crear_cagada(cls.usuario, horas_atras=2)
        cls.ajena = crear_cagada(cls.otro, horas_atras=1)

        Cagada.objects.filter(id=cls.favorita.id).update(favorita=True)

    def setUp(self):

        self.client.force_login(self.usuario)

    def url(self, cagada):

        return reverse('marcar_favorita', args=[cagada.id])

    def test_por_defecto_no_es_favorita(self):

        self.assertFalse(self.normal.favorita)

    def test_marcar_y_desmarcar(self):

        self.client.post(self.url(self.normal))
        self.normal.refresh_from_db()
        self.assertTrue(self.normal.favorita)

        self.client.post(self.url(self.normal))
        self.normal.refresh_from_db()
        self.assertFalse(self.normal.favorita)

    def test_marcar_no_cambia_nada_mas(self):

        duracion = self.normal.duracion
        inicio = self.normal.hora_inicio_cagada

        self.client.post(self.url(self.normal))
        self.normal.refresh_from_db()

        self.assertEqual(self.normal.duracion, duracion)
        self.assertEqual(self.normal.hora_inicio_cagada, inicio)

    def test_get_no_permitido(self):

        respuesta = self.client.get(self.url(self.normal))

        self.assertEqual(respuesta.status_code, 405)

        self.normal.refresh_from_db()
        self.assertFalse(self.normal.favorita)

    def test_cagada_ajena_da_404(self):

        respuesta = self.client.post(self.url(self.ajena))

        self.assertEqual(respuesta.status_code, 404)

        self.ajena.refresh_from_db()
        self.assertFalse(self.ajena.favorita)

    def test_sin_sesion_manda_al_login(self):

        self.client.logout()

        respuesta = self.client.post(self.url(self.normal))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('login'), respuesta['Location'])

    def test_respuesta_json(self):

        respuesta = self.client.post(
            self.url(self.normal),
            HTTP_ACCEPT='application/json'
        )

        self.assertEqual(respuesta.json(), {'ok': True, 'favorita': True})

    def test_sin_js_vuelve_a_next_con_sus_filtros(self):

        destino = reverse('historial_cagadas') + '?favoritas=on&orden=antiguas'

        respuesta = self.client.post(self.url(self.normal), {'next': destino})

        self.assertRedirects(respuesta, destino, fetch_redirect_response=False)

    def test_next_de_otra_web_se_ignora(self):

        respuesta = self.client.post(
            self.url(self.normal),
            {'next': 'https://malo.example.com/'}
        )

        self.assertRedirects(
            respuesta,
            reverse('historial_cagadas'),
            fetch_redirect_response=False
        )

    def test_filtro_solo_favoritas(self):

        respuesta = self.client.get(
            reverse('historial_cagadas'),
            {'favoritas': 'on'}
        )

        ids = [c.id for c in respuesta.context['cagadas']]

        self.assertEqual(ids, [self.favorita.id])
        self.assertEqual(respuesta.context['filtros_activos'], 1)

    def test_estrella_en_historial_y_detalle(self):

        historial = self.client.get(reverse('historial_cagadas'))

        self.assertContains(historial, self.url(self.normal))
        self.assertContains(historial, 'aria-pressed="true"', count=1)

        detalle = self.client.get(reverse('detalle_cagada', args=[self.favorita.id]))

        self.assertContains(detalle, self.url(self.favorita))
        self.assertContains(detalle, 'boton-favorita is-favorita con-texto')

    def test_las_favoritas_no_se_ven_en_el_feed(self):

        Cagada.objects.filter(id=self.favorita.id).update(visible_para_otros=True)

        respuesta = self.client.get(reverse('feed_cagadas'))

        self.assertNotContains(respuesta, 'boton-favorita')
