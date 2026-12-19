"""
Tests de la página «Salud» (apps/salud).

Se ejecutan con:
    python manage.py test tests.test_salud    (solo estos)
    python manage.py test                      (todos)

- La página existe, pide sesión, sale en la barra y muestra las
  referencias de «Lo normal» con los números de referencias.py.
- comparar_con_referencia() (salud.py): ventanas, hora de Bogotá, cada
  métrica con sus estados y límites, mínimos de datos y una sola consulta.
- Sección «Tú» (presentacion.py y la página): aviso de registro, selector de
  ventana, una tarjeta por métrica con su estado, faltan datos, medidores,
  textos y aviso médico.
"""

import re
from datetime import date, datetime, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.cagadas.models import Cagada
from apps.salud.salud import (
    ALERTAS_REPETIDAS,
    ATENCION,
    BIEN,
    FUERA,
    INFO,
    MINIMO_CAGADAS,
    MINIMO_DIAS,
    SIN_DATOS,
    VENTANA_POR_DEFECTO,
    comparar_con_referencia,
    ventana_valida,
)

from apps.salud.presentacion import seccion_tu
from apps.salud.referencias import (
    DIAS_SIN_CAGAR_MAXIMO,
    DURACION_MAXIMA_RECOMENDADA,
    FRECUENCIA_MAXIMA_DIA,
    FRECUENCIA_MINIMA_SEMANA,
    FUENTES,
    PORCENTAJE_ROMA,
    TARJETAS_NORMALES,
)


def crear_usuario(nombre):

    return get_user_model().objects.create_user(
        username=nombre,
        email=f'{nombre}@example.com',
        password='clave-de-prueba-123'
    )


# El enlace «Salud» de la barra marcado como activo
ENLACE_ACTIVO = re.compile(
    r'href="/salud/"\s+class="navbar-link is-active"'
)


class PaginaSaludTests(TestCase):

    def setUp(self):

        self.usuaria = crear_usuario('ana')
        self.client.force_login(self.usuaria)

    def ver_salud(self):

        return self.client.get(reverse('salud'))

    def test_la_url_es_salud(self):

        self.assertEqual(reverse('salud'), '/salud/')

    def test_sin_sesion_manda_al_login(self):

        self.client.logout()

        self.assertRedirects(
            self.ver_salud(),
            f"{reverse('login')}?next={reverse('salud')}",
            fetch_redirect_response=False
        )

    def test_se_ve_con_sesion(self):

        respuesta = self.ver_salud()

        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, 'salud/salud.html')

    def test_el_enlace_de_la_barra_queda_activo(self):

        html = self.ver_salud().content.decode()

        self.assertRegex(html, ENLACE_ACTIVO)

    def test_en_otras_paginas_el_enlace_sale_sin_activar(self):

        respuesta = self.client.get(reverse('historial_cagadas'))

        self.assertContains(respuesta, 'href="/salud/"')
        self.assertNotRegex(respuesta.content.decode(), ENLACE_ACTIVO)

    def test_muestra_el_aviso_de_que_no_es_consejo_medico(self):

        self.assertContains(self.ver_salud(), 'no es consejo médico')

    def test_muestra_todas_las_tarjetas_de_lo_normal(self):

        respuesta = self.ver_salud()

        for tarjeta in TARJETAS_NORMALES:

            with self.subTest(tarjeta=tarjeta['clave']):

                self.assertContains(respuesta, f'id="normal-{tarjeta["clave"]}"')
                self.assertContains(respuesta, tarjeta['valor'])

    def test_los_textos_usan_las_constantes(self):

        textos = {
            tarjeta['clave']: tarjeta['valor'] + ' ' + tarjeta['texto']
            for tarjeta in TARJETAS_NORMALES
        }

        minutos = int(DURACION_MAXIMA_RECOMENDADA.total_seconds() // 60)

        self.assertIn(f'De {FRECUENCIA_MINIMA_SEMANA} a la semana', textos['frecuencia'])
        self.assertIn(f'a {FRECUENCIA_MAXIMA_DIA} al día', textos['frecuencia'])
        self.assertIn(f'máximo {minutos}', textos['duracion'])
        self.assertIn(f'más del {PORCENTAJE_ROMA} %', textos['consistencia'])
        self.assertIn(f'No más de {DIAS_SIN_CAGAR_MAXIMO} seguidos', textos['dias_sin'])

    def test_enlaza_las_fuentes_en_otra_pestana(self):

        respuesta = self.ver_salud()

        for nombre, url in FUENTES:

            with self.subTest(fuente=nombre):

                self.assertContains(
                    respuesta,
                    f'<a href="{url}" target="_blank" rel="noopener noreferrer">'
                )


# =========================================================
# comparar_con_referencia() (salud.py)
# =========================================================

HOY = date(2026, 12, 15)

MARRON = '#6f3d14'
VERDE = '#556b2f'
ROJO = '#c0392b'
NEGRO = '#1e1a17'

# Consultas como mucho: todo sale de una sola
MAXIMO_CONSULTAS = 1


class ComparacionTestCase(TestCase):

    def setUp(self):

        self.usuaria = crear_usuario('ana')
        self.hoy = HOY

    def crear(
        self,
        hace=0,
        hora=8,
        minutos=5,
        consistencia=None,
        color=MARRON,
        usuario=None,
    ):
        """Cagada `hace` días antes de self.hoy, a la `hora` de Bogotá."""

        dia = self.hoy - timedelta(days=hace)

        inicio = timezone.make_aware(
            datetime(dia.year, dia.month, dia.day, hora, 0)
        )

        return Cagada.objects.create(
            usuario=usuario or self.usuaria,
            hora_inicio_cagada=inicio,
            hora_final_cagada=inicio + timedelta(minutes=minutos),
            calificacion=3,
            color=color,
            consistencia=consistencia,
        )

    def comparar(self, ventana=VENTANA_POR_DEFECTO):

        return comparar_con_referencia(
            Cagada.objects.filter(usuario=self.usuaria),
            ventana,
            hoy=HOY
        )

    def metrica(self, clave, ventana=VENTANA_POR_DEFECTO):

        return self.comparar(ventana)['metricas'][clave]


class VentanaTests(ComparacionTestCase):

    def test_ventana_desconocida_da_la_por_defecto(self):

        self.assertEqual(ventana_valida('30'), '30')
        self.assertEqual(ventana_valida('todo'), 'todo')
        self.assertEqual(ventana_valida('7'), VENTANA_POR_DEFECTO)
        self.assertEqual(ventana_valida(None), VENTANA_POR_DEFECTO)

    def test_sin_cagadas(self):

        resultado = self.comparar()

        self.assertEqual(resultado['total'], 0)
        self.assertEqual(resultado['dias'], 0)
        self.assertIsNone(resultado['metricas'])

    def test_una_sola_consulta(self):

        for hace in range(10):
            self.crear(hace=hace, consistencia=Cagada.NORMAL)

        with self.assertNumQueries(MAXIMO_CONSULTAS):
            self.comparar()

    def test_30_dias_deja_fuera_lo_anterior(self):

        self.crear(hace=29)
        self.crear(hace=30)

        resultado = self.comparar('30')

        self.assertEqual(resultado['desde'], HOY - timedelta(days=29))
        self.assertEqual(resultado['dias'], 30)
        self.assertEqual(resultado['total'], 1)

    def test_90_dias(self):

        self.crear(hace=89)
        self.crear(hace=90)

        self.assertEqual(self.comparar('90')['total'], 1)

    def test_todo_empieza_en_la_primera(self):

        self.crear(hace=200)
        self.crear(hace=1)

        resultado = self.comparar('todo')

        self.assertEqual(resultado['desde'], HOY - timedelta(days=200))
        self.assertEqual(resultado['dias'], 201)
        self.assertEqual(resultado['total'], 2)

    def test_historial_corto_empieza_en_la_primera(self):

        self.crear(hace=9)

        resultado = self.comparar('30')

        self.assertEqual(resultado['desde'], HOY - timedelta(days=9))
        self.assertEqual(resultado['dias'], 10)

    def test_cuenta_publicas_y_privadas_pero_no_las_de_otros(self):

        self.crear(hace=1)
        Cagada.objects.filter(usuario=self.usuaria).update(visible_para_otros=True)
        self.crear(hace=2)
        self.crear(hace=3, usuario=crear_usuario('otra'))

        self.assertEqual(self.comparar()['total'], 2)

    def test_las_fechas_son_de_bogota(self):

        # 23:00 en Bogotá ya es el día siguiente en UTC
        self.crear(hace=30, hora=23)

        resultado = self.comparar('30')

        self.assertEqual(resultado['total'], 0)
        self.assertEqual(
            self.comparar('todo')['desde'],
            HOY - timedelta(days=30)
        )

    def test_resumen_cuenta_los_estados(self):

        for hace in range(7):
            self.crear(hace=hace, consistencia=Cagada.NORMAL)

        resumen = self.comparar()['resumen']

        self.assertEqual(sum(resumen.values()), 6)
        self.assertEqual(resumen[INFO], 1)


class FrecuenciaTests(ComparacionTestCase):

    def test_pocos_dias_no_se_califica(self):

        self.crear(hace=MINIMO_DIAS - 2)

        frecuencia = self.metrica('frecuencia')

        self.assertEqual(frecuencia['estado'], SIN_DATOS)
        self.assertEqual(frecuencia['faltan'], 1)
        self.assertEqual(frecuencia['unidad'], 'días')

    def test_una_al_dia_esta_bien(self):

        for hace in range(7):
            self.crear(hace=hace)

        frecuencia = self.metrica('frecuencia')

        self.assertEqual(frecuencia['estado'], BIEN)
        self.assertEqual(frecuencia['por_semana'], 7.0)
        self.assertEqual(frecuencia['por_dia'], 1.0)

    def test_menos_de_3_a_la_semana_es_fuera(self):

        self.crear(hace=6)
        self.crear(hace=0)

        frecuencia = self.metrica('frecuencia')

        self.assertEqual(frecuencia['estado'], FUERA)
        self.assertTrue(frecuencia['pocas'])

    def test_justo_3_a_la_semana_es_atencion(self):

        for hace in (6, 3, 0):
            self.crear(hace=hace)

        self.assertEqual(self.metrica('frecuencia')['estado'], ATENCION)

    def test_mas_de_3_al_dia_es_fuera(self):

        for hace in range(7):
            for hora in (6, 9, 12, 15):
                self.crear(hace=hace, hora=hora)

        frecuencia = self.metrica('frecuencia')

        self.assertEqual(frecuencia['estado'], FUERA)
        self.assertTrue(frecuencia['muchas'])

    def test_cerca_de_3_al_dia_es_atencion(self):

        for hace in range(7):
            for hora in (6, 12, 18):
                self.crear(hace=hace, hora=hora)

        self.assertEqual(self.metrica('frecuencia')['estado'], ATENCION)


class DuracionTests(ComparacionTestCase):

    def test_pocas_cagadas_no_se_califica(self):

        for hace in range(MINIMO_CAGADAS - 1):
            self.crear(hace=hace)

        duracion = self.metrica('duracion')

        self.assertEqual(duracion['estado'], SIN_DATOS)
        self.assertEqual(duracion['faltan'], 1)
        self.assertEqual(duracion['unidad'], 'cagadas')

    def test_cortas_esta_bien(self):

        for hace in range(5):
            self.crear(hace=hace, minutos=4)

        duracion = self.metrica('duracion')

        self.assertEqual(duracion['estado'], BIEN)
        self.assertEqual(duracion['promedio'], timedelta(minutes=4))
        self.assertEqual(duracion['largas'], 0)

    def test_promedio_de_mas_de_10_min_es_fuera(self):

        for hace in range(5):
            self.crear(hace=hace, minutos=12)

        self.assertEqual(self.metrica('duracion')['estado'], FUERA)

    def test_justo_10_min_no_cuenta_como_larga(self):

        for hace in range(5):
            self.crear(hace=hace, minutos=10)

        duracion = self.metrica('duracion')

        self.assertEqual(duracion['estado'], BIEN)
        self.assertEqual(duracion['largas'], 0)

    def test_muchas_largas_con_buen_promedio_es_atencion(self):

        for hace, minutos in enumerate((3, 3, 3, 11, 11)):
            self.crear(hace=hace, minutos=minutos)

        duracion = self.metrica('duracion')

        self.assertEqual(duracion['estado'], ATENCION)
        self.assertEqual(duracion['largas'], 2)
        self.assertEqual(duracion['porcentaje_largas'], 40)


class ConsistenciaTests(ComparacionTestCase):

    def crear_varias(self, *valores):

        for hace, valor in enumerate(valores):
            self.crear(hace=hace, consistencia=valor)

    def test_sin_indicar_no_cuenta(self):

        self.crear_varias(
            Cagada.NORMAL, Cagada.NORMAL, Cagada.NORMAL, Cagada.NORMAL,
            None, None,
        )

        consistencia = self.metrica('consistencia')

        self.assertEqual(consistencia['estado'], SIN_DATOS)
        self.assertEqual(consistencia['faltan'], 1)
        self.assertEqual(consistencia['con_dato'], 4)
        self.assertEqual(consistencia['total'], 6)

    def test_casi_todas_normales_esta_bien(self):

        self.crear_varias(*[Cagada.NORMAL] * 5, None)

        consistencia = self.metrica('consistencia')

        self.assertEqual(consistencia['estado'], BIEN)
        self.assertEqual(consistencia['porcentaje_normal'], 100)
        self.assertEqual(consistencia['con_dato'], 5)
        self.assertEqual(consistencia['total'], 6)

    def test_reparto_en_el_orden_de_las_opciones(self):

        self.crear_varias(
            Cagada.DURA, Cagada.NORMAL, Cagada.NORMAL, Cagada.NORMAL,
            Cagada.BLANDA,
        )

        reparto = self.metrica('consistencia')['reparto']

        self.assertEqual(
            [item['valor'] for item in reparto],
            [valor for valor, _ in Cagada.CONSISTENCIAS]
        )
        self.assertEqual(
            [item['porcentaje'] for item in reparto],
            [20, 60, 20, 0]
        )

    def test_dura_en_mas_del_25_es_estrenimiento(self):

        self.crear_varias(
            Cagada.DURA, Cagada.DURA, Cagada.NORMAL, Cagada.NORMAL,
            Cagada.NORMAL,
        )

        consistencia = self.metrica('consistencia')

        self.assertEqual(consistencia['estado'], FUERA)
        self.assertTrue(consistencia['estrenimiento'])
        self.assertFalse(consistencia['diarrea'])

    def test_justo_el_25_no_es_fuera(self):

        self.crear_varias(
            Cagada.DURA, Cagada.DURA, *[Cagada.NORMAL] * 6
        )

        consistencia = self.metrica('consistencia')

        self.assertEqual(consistencia['estado'], BIEN)
        self.assertFalse(consistencia['estrenimiento'])

    def test_liquida_en_mas_del_25_es_diarrea(self):

        self.crear_varias(
            Cagada.LIQUIDA, Cagada.LIQUIDA, Cagada.NORMAL, Cagada.NORMAL,
            Cagada.NORMAL,
        )

        consistencia = self.metrica('consistencia')

        self.assertEqual(consistencia['estado'], FUERA)
        self.assertTrue(consistencia['diarrea'])

    def test_pocas_normales_es_atencion(self):

        self.crear_varias(
            Cagada.BLANDA, Cagada.BLANDA, Cagada.BLANDA, Cagada.NORMAL,
            Cagada.NORMAL,
        )

        self.assertEqual(self.metrica('consistencia')['estado'], ATENCION)


class DiasSinTests(ComparacionTestCase):

    def test_pocos_dias_no_se_califica(self):

        self.crear(hace=2)

        self.assertEqual(self.metrica('dias_sin')['estado'], SIN_DATOS)

    def test_todos_los_dias_esta_bien(self):

        for hace in range(7):
            self.crear(hace=hace)

        dias_sin = self.metrica('dias_sin')

        self.assertEqual(dias_sin['estado'], BIEN)
        self.assertEqual(dias_sin['mayor'], 0)
        self.assertEqual(dias_sin['actual'], 0)

    def test_hueco_de_4_dias_es_fuera(self):

        self.crear(hace=8)
        self.crear(hace=3)
        self.crear(hace=0)

        dias_sin = self.metrica('dias_sin')

        self.assertEqual(dias_sin['estado'], FUERA)
        self.assertEqual(dias_sin['mayor'], 4)

    def test_hueco_de_3_dias_es_atencion(self):

        self.crear(hace=8)
        self.crear(hace=4)
        self.crear(hace=2)
        self.crear(hace=0)

        dias_sin = self.metrica('dias_sin')

        self.assertEqual(dias_sin['estado'], ATENCION)
        self.assertEqual(dias_sin['mayor'], 3)

    def test_los_dias_que_lleva_sin_ir_cuentan(self):

        for hace in range(6, 15):
            self.crear(hace=hace)

        dias_sin = self.metrica('dias_sin')

        self.assertEqual(dias_sin['actual'], 6)
        self.assertEqual(dias_sin['mayor'], 6)
        self.assertEqual(dias_sin['estado'], FUERA)

    def test_un_hueco_que_termina_dentro_de_la_ventana_cuenta(self):

        # De hace 40 a hace 25: 14 días sin ir; termina dentro de los 30
        self.crear(hace=40)

        for hace in range(26):
            self.crear(hace=hace)

        self.assertEqual(self.metrica('dias_sin', '30')['mayor'], 14)

    def test_un_hueco_anterior_a_la_ventana_no_cuenta(self):

        # De hace 60 a hace 39: 20 días sin ir, todo antes de los 30
        self.crear(hace=60)

        for hace in range(40):
            self.crear(hace=hace)

        self.assertEqual(self.metrica('dias_sin', '30')['mayor'], 0)
        self.assertEqual(self.metrica('dias_sin', 'todo')['mayor'], 20)


class ColorTests(ComparacionTestCase):

    def crear_varias(self, *colores):

        for hace, color in enumerate(colores):
            self.crear(hace=hace, color=color)

    def test_todo_marron_esta_bien(self):

        self.crear_varias(*[MARRON] * 5)

        color = self.metrica('color')

        self.assertEqual(color['estado'], BIEN)
        self.assertEqual(color['porcentaje_normal'], 100)
        self.assertEqual(color['alertas'], [])

    def test_un_rojo_suelto_es_atencion(self):

        self.crear_varias(ROJO, *[MARRON] * 4)

        color = self.metrica('color')

        self.assertEqual(color['estado'], ATENCION)
        self.assertEqual(color['alertas'], [{'familia': 'rojo', 'cantidad': 1}])
        self.assertFalse(color['alerta_repetida'])

    def test_un_color_de_alerta_repetido_es_fuera(self):

        self.crear_varias(*[NEGRO] * ALERTAS_REPETIDAS, *[MARRON] * 4)

        color = self.metrica('color')

        self.assertEqual(color['estado'], FUERA)
        self.assertTrue(color['alerta_repetida'])

    def test_alertas_distintas_no_se_suman(self):

        self.crear_varias(ROJO, NEGRO, *[MARRON] * 4)

        self.assertEqual(self.metrica('color')['estado'], ATENCION)

    def test_poco_marron_es_atencion(self):

        self.crear_varias(VERDE, VERDE, VERDE, MARRON, MARRON)

        color = self.metrica('color')

        self.assertEqual(color['estado'], ATENCION)
        self.assertEqual(color['porcentaje_dieta'], 60)
        self.assertEqual(color['alertas'], [])


class HorarioTests(ComparacionTestCase):

    def test_reparto_por_franjas_e_informativo(self):

        for hace, hora in enumerate((7, 8, 11, 13, 21)):
            self.crear(hace=hace, hora=hora)

        horario = self.metrica('horario')

        self.assertEqual(horario['estado'], INFO)
        self.assertEqual(horario['principal']['clave'], 'manana')
        self.assertEqual(
            [franja['porcentaje'] for franja in horario['franjas']],
            [0, 60, 20, 20]
        )

    def test_empate_gana_la_franja_mas_temprana(self):

        for hace, hora in enumerate((3, 4, 14, 15, 22)):
            self.crear(hace=hace, hora=hora)

        self.assertEqual(
            self.metrica('horario')['principal']['clave'],
            'madrugada'
        )


# =========================================================
# Sección «Tú» (presentacion.py y la página)
# =========================================================

def tarjeta_de(seccion, clave):

    return next(
        tarjeta
        for tarjeta in seccion['tarjetas']
        if tarjeta['clave'] == clave
    )


class PresentacionTests(ComparacionTestCase):

    def seccion(self, ventana=VENTANA_POR_DEFECTO):

        return seccion_tu(self.comparar(ventana))

    def test_sin_cagadas_no_hay_tarjetas(self):

        seccion = self.seccion()

        self.assertEqual(seccion['tarjetas'], [])
        self.assertEqual(seccion['resumen'], [])

    def test_una_tarjeta_por_metrica_en_orden(self):

        self.crear()

        self.assertEqual(
            [tarjeta['clave'] for tarjeta in self.seccion()['tarjetas']],
            ['frecuencia', 'duracion', 'consistencia', 'dias_sin', 'color', 'horario']
        )

    def test_faltan_datos_en_singular_y_plural(self):

        for hace in range(MINIMO_CAGADAS - 1):
            self.crear(hace=hace)

        seccion = self.seccion()

        self.assertEqual(
            tarjeta_de(seccion, 'duracion')['detalle'],
            'Falta 1 cagada para calcularlo.'
        )
        self.assertEqual(
            tarjeta_de(seccion, 'frecuencia')['detalle'],
            'Faltan 3 días para calcularlo.'
        )

    def test_numeros_con_coma(self):

        # 5 en 14 días: 2,5 a la semana
        for hace in (13, 10, 7, 4, 0):
            self.crear(hace=hace)

        self.assertEqual(
            tarjeta_de(self.seccion(), 'frecuencia')['valor'],
            '2,5 a la semana'
        )

    def test_el_medidor_se_corta_al_final_de_la_escala(self):

        for hace in range(7):
            for hora in (5, 8, 11, 14, 17):
                self.crear(hace=hace, hora=hora)

        medidor = tarjeta_de(self.seccion(), 'frecuencia')['medidor']

        self.assertEqual(medidor['marca'], 100)
        self.assertLess(medidor['desde'], medidor['hasta'])

    def test_la_consistencia_dice_en_cuantas_se_basa(self):

        for hace in range(5):
            self.crear(hace=hace, consistencia=Cagada.NORMAL)

        self.crear(hace=5)

        tarjeta = tarjeta_de(self.seccion(), 'consistencia')

        self.assertIn('Basado en 5 de tus 6 cagadas', tarjeta['nota'])

    def test_sin_nota_si_todas_tienen_consistencia(self):

        for hace in range(5):
            self.crear(hace=hace, consistencia=Cagada.NORMAL)

        self.assertEqual(tarjeta_de(self.seccion(), 'consistencia')['nota'], '')

    def test_aviso_medico_solo_si_un_color_de_alerta_se_repite(self):

        for hace in range(4):
            self.crear(hace=hace)

        self.crear(hace=4, color=NEGRO)

        self.assertEqual(self.seccion()['aviso_medico'], '')

        self.crear(hace=5, color=NEGRO)

        aviso = self.seccion()['aviso_medico']

        self.assertIn('puede ser sangre', aviso)
        self.assertIn('consulta a un médico', aviso)

    def test_resumen_sin_estados_vacios(self):

        for hace in range(7):
            self.crear(hace=hace, consistencia=Cagada.NORMAL)

        resumen = self.seccion()['resumen']

        self.assertEqual([item['estado'] for item in resumen], [BIEN])
        self.assertEqual(resumen[0]['cantidad'], 5)


class SeccionTuPaginaTests(ComparacionTestCase):

    def setUp(self):

        super().setUp()

        # La vista usa la fecha real: las cagadas se crean relativas a hoy
        self.hoy = timezone.localdate()
        self.client.force_login(self.usuaria)

    def ver(self, **parametros):

        return self.client.get(reverse('salud'), parametros)

    def assertEstado(self, respuesta, clave, estado):

        self.assertRegex(
            respuesta.content.decode(),
            rf'class="card tu-tarjeta estado-{estado}"\s+id="tu-{clave}"'
        )

    def test_sin_cagadas_invita_a_registrar(self):

        respuesta = self.ver()

        self.assertContains(respuesta, 'Todavía no has registrado cagadas')
        self.assertNotContains(respuesta, 'id="tu-frecuencia"')

    def test_avisa_que_solo_cuenta_lo_registrado(self):

        self.crear()

        self.assertContains(
            self.ver(),
            'solo con las cagadas que registras'
        )

    def test_muestra_todas_las_tarjetas(self):

        self.crear()

        respuesta = self.ver()

        for clave in ('frecuencia', 'duracion', 'consistencia', 'dias_sin', 'color', 'horario'):

            with self.subTest(clave=clave):
                self.assertContains(respuesta, f'id="tu-{clave}"')

    def test_ventana_por_defecto_y_elegida(self):

        self.crear()

        marcada = (
            r'href="\?ventana={}#tu"\s+data-actualizar-seccion="tu"\s+'
            r'class="btn btn-sm btn-primary"\s+aria-current="true"'
        )

        self.assertRegex(self.ver().content.decode(), marcada.format('30'))
        self.assertRegex(self.ver(ventana='90').content.decode(), marcada.format('90'))
        self.assertRegex(self.ver(ventana='todo').content.decode(), marcada.format('todo'))
        self.assertRegex(self.ver(ventana='mal').content.decode(), marcada.format('30'))

    def test_el_selector_cambia_la_seccion_sin_recargar(self):

        # main.js usa data-actualizar-seccion para cambiar solo #tu
        self.crear()

        html = self.ver().content.decode()

        for ventana in ('30', '90', 'todo'):

            with self.subTest(ventana=ventana):

                self.assertRegex(
                    html,
                    rf'href="\?ventana={ventana}#tu"\s+'
                    r'data-actualizar-seccion="tu"'
                )

    def test_sin_cagadas_el_selector_tambien_cambia_la_seccion(self):

        self.assertContains(self.ver(), 'data-actualizar-seccion="tu"', count=3)

    def test_la_ventana_cambia_lo_que_se_cuenta(self):

        self.crear(hace=0)
        self.crear(hace=60)

        self.assertContains(self.ver(), '· 1 cagada')
        self.assertContains(self.ver(ventana='90'), '· 2 cagadas')

    def test_cada_estado_se_pinta_en_su_tarjeta(self):

        # 2 en 7 días: frecuencia fuera; 7 colores marrones: bien
        self.crear(hace=6, minutos=4)
        self.crear(hace=0, minutos=4)

        respuesta = self.ver()

        self.assertEstado(respuesta, 'frecuencia', FUERA)
        self.assertEstado(respuesta, 'duracion', SIN_DATOS)
        self.assertEstado(respuesta, 'horario', SIN_DATOS)

        for hace in range(1, 6):
            self.crear(hace=hace, minutos=4)

        respuesta = self.ver()

        self.assertEstado(respuesta, 'frecuencia', BIEN)
        self.assertEstado(respuesta, 'duracion', BIEN)
        self.assertEstado(respuesta, 'horario', INFO)

    def test_aviso_medico_en_la_pagina(self):

        for hace in range(4):
            self.crear(hace=hace)

        self.crear(hace=4, color=NEGRO)
        self.crear(hace=5, color=NEGRO)

        self.assertContains(self.ver(), 'class="alert alert-error salud-aviso-medico"')

    def test_no_cuenta_las_de_otros_usuarios(self):

        self.crear(usuario=crear_usuario('otra'))

        self.assertContains(self.ver(), 'Todavía no has registrado cagadas')
