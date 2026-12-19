"""
Insights automáticos: frases cortas con lo más llamativo de los datos.

Se calculan con todas las cagadas del usuario (públicas y privadas) en una
sola consulta. Cada regla solo produce una frase si hay datos suficientes
(MINIMO_POR_GRUPO en cada lado de la comparación) y la diferencia es clara
(DIFERENCIA_MINIMA % en duraciones y conteos, DIFERENCIA_MINIMA_NOTA puntos
en calificaciones), para no sacar conclusiones con dos datos sueltos.

Familias (una frase de cada una primero, en este orden):
tendencia, tiempo (días y horas), lugares y categorías.
"""

from collections import Counter, defaultdict
from datetime import timedelta

from django.utils import formats, timezone
from django.utils.html import format_html

from apps.cagadas.models import Cagada


# Por debajo de este total no se muestra ningún insight
MINIMO_CAGADAS = 5

# Cagadas mínimas en cada grupo que se compara (un día, un lugar, «antes»…)
MINIMO_POR_GRUPO = 2

# Diferencia mínima (%) en duraciones y conteos
DIFERENCIA_MINIMA = 20

# Diferencia mínima (puntos de 0 a 5) en calificaciones
DIFERENCIA_MINIMA_NOTA = 0.5

# Porcentaje mínimo de cagadas en la franja de 2 horas más habitual
FRANJA_MINIMA = 30

# Ventana de la tendencia reciente
DIAS_RECIENTES = 28

MAXIMO_INSIGHTS = 4

ORDEN_FAMILIAS = ['tendencia', 'tiempo', 'lugares', 'categorias']

# Nombres en plural según date.weekday() (0 = lunes)
DIAS_PLURAL = [
    'lunes',
    'martes',
    'miércoles',
    'jueves',
    'viernes',
    'sábados',
    'domingos',
]


# =========================================================
# UTILIDADES
# =========================================================

def _media(valores):
    """Media de los valores que no son None; None si no hay ninguno."""

    valores = [valor for valor in valores if valor is not None]

    if not valores:
        return None

    return sum(valores) / len(valores)


def _diferencia_relativa(valor, referencia):
    """Diferencia en % de `valor` respecto a `referencia` (None si no se puede)."""

    if valor is None or not referencia:
        return None

    return (valor - referencia) / referencia * 100


def _porcentaje(valor):
    """Entero sin signo para escribir «un 40 %»."""

    return round(abs(valor))


def _nota(valor):
    """
    Nota con un decimal y la coma del idioma («4,1»). Se redondea antes:
    number_format corta los decimales de un float (4,67 saldría «4,6»).
    """

    return formats.number_format(round(valor, 1), 1)


def _mas_o_menos(diferencia):

    return 'más' if diferencia > 0 else 'menos'


def _insight(familia, clave, icono, texto, peso):

    return {
        'familia': familia,
        'clave': clave,
        'icono': icono,
        'texto': texto,
        'peso': peso,
    }


def _comparar_duracion(grupo, resto):
    """Diferencia relativa de duración media entre dos listas de registros."""

    if len(grupo) < MINIMO_POR_GRUPO or len(resto) < MINIMO_POR_GRUPO:
        return None

    return _diferencia_relativa(
        _media(registro['segundos'] for registro in grupo),
        _media(registro['segundos'] for registro in resto)
    )


def _comparar_nota(grupo, resto):
    """(nota media del grupo, diferencia en puntos con el resto) o None."""

    if len(grupo) < MINIMO_POR_GRUPO or len(resto) < MINIMO_POR_GRUPO:
        return None

    media_grupo = _media(registro['nota'] for registro in grupo)
    media_resto = _media(registro['nota'] for registro in resto)

    return media_grupo, media_grupo - media_resto


# =========================================================
# REGLAS (cada una devuelve una lista de candidatos)
# =========================================================

def _tendencia(registros, hoy):
    """Últimas 4 semanas frente a todo lo anterior: duración y nota."""

    desde = hoy - timedelta(days=DIAS_RECIENTES - 1)

    recientes = [r for r in registros if r['fecha'] >= desde]
    antes = [r for r in registros if r['fecha'] < desde]

    candidatos = []

    diferencia = _comparar_duracion(recientes, antes)

    if diferencia is not None and abs(diferencia) >= DIFERENCIA_MINIMA:
        candidatos.append(_insight(
            'tendencia',
            'tendencia_duracion',
            '📉' if diferencia < 0 else '📈',
            format_html(
                'En las últimas 4 semanas tardas un <strong>{} % {}</strong> que antes.',
                _porcentaje(diferencia),
                _mas_o_menos(diferencia)
            ),
            abs(diferencia)
        ))

    nota = _comparar_nota(recientes, antes)

    if nota is not None and abs(nota[1]) >= DIFERENCIA_MINIMA_NOTA:
        media, diferencia = nota
        candidatos.append(_insight(
            'tendencia',
            'tendencia_nota',
            '⭐',
            format_html(
                'Tu nota de las últimas 4 semanas (<strong>{}</strong>) es '
                '<strong>{} puntos más {}</strong> que antes.',
                _nota(media),
                _nota(abs(diferencia)),
                'alta' if diferencia > 0 else 'baja'
            ),
            abs(diferencia) / 5 * 100
        ))

    return candidatos


def _tiempo(registros):
    """Día de la semana más fuerte, franja horaria y fines de semana."""

    total = len(registros)
    candidatos = []

    # --- Día con más cagadas frente al promedio de los otros seis
    por_dia = Counter(r['fecha'].weekday() for r in registros)
    ranking = por_dia.most_common(2)

    dia, cantidad = ranking[0]
    empate = len(ranking) > 1 and ranking[1][1] == cantidad
    promedio_resto = (total - cantidad) / 6

    diferencia = _diferencia_relativa(cantidad, promedio_resto)

    if (
        not empate
        and cantidad >= MINIMO_POR_GRUPO
        and diferencia is not None
        and diferencia >= DIFERENCIA_MINIMA
    ):
        candidatos.append(_insight(
            'tiempo',
            'dia_fuerte',
            '📅',
            format_html(
                'Los <strong>{}</strong> registras un <strong>{} % más</strong> '
                'que el promedio del resto de días.',
                DIAS_PLURAL[dia],
                _porcentaje(diferencia)
            ),
            diferencia
        ))

    # --- Franja de 2 horas con más cagadas (puede cruzar la medianoche)
    por_hora = Counter(r['hora'] for r in registros)

    inicio, en_franja = max(
        (
            (hora, por_hora[hora] + por_hora[(hora + 1) % 24])
            for hora in range(24)
        ),
        key=lambda par: par[1]
    )

    proporcion = en_franja / total * 100

    if en_franja >= MINIMO_POR_GRUPO and proporcion >= FRANJA_MINIMA:
        candidatos.append(_insight(
            'tiempo',
            'franja',
            '🕐',
            format_html(
                'Tu franja más habitual es entre las <strong>{}:00 y las {}:00</strong>: '
                'ahí cae el <strong>{} %</strong> de tus cagadas.',
                f'{inicio:02d}',
                f'{(inicio + 2) % 24:02d}',
                _porcentaje(proporcion)
            ),
            proporcion
        ))

    # --- Fin de semana frente a entre semana (duración)
    finde = [r for r in registros if r['fecha'].weekday() >= 5]
    semana = [r for r in registros if r['fecha'].weekday() < 5]

    diferencia = _comparar_duracion(finde, semana)

    if diferencia is not None and abs(diferencia) >= DIFERENCIA_MINIMA:
        candidatos.append(_insight(
            'tiempo',
            'fin_de_semana',
            '🛋️',
            format_html(
                'Los fines de semana tardas un <strong>{} % {}</strong> que entre semana.',
                _porcentaje(diferencia),
                _mas_o_menos(diferencia)
            ),
            abs(diferencia)
        ))

    return candidatos


def _agrupar(registros, clave):
    """{valor de la clave: registros}, sin los registros donde vale None."""

    grupos = defaultdict(list)

    for registro in registros:
        if registro[clave] is not None:
            grupos[registro[clave]].append(registro)

    return grupos


def _lugares(registros):
    """El lugar donde más cambia la duración y el de mejor nota."""

    candidatos = []
    duraciones = []
    notas = []

    for lugar_id, grupo in _agrupar(registros, 'lugar_id').items():

        resto = [r for r in registros if r['lugar_id'] != lugar_id]
        nombre = grupo[0]['lugar']

        diferencia = _comparar_duracion(grupo, resto)

        if diferencia is not None:
            duraciones.append((abs(diferencia), nombre, diferencia))

        nota = _comparar_nota(grupo, resto)

        if nota is not None:
            notas.append((nota[1], nombre, nota[0]))

    if duraciones:

        peso, nombre, diferencia = max(duraciones)

        if peso >= DIFERENCIA_MINIMA:
            candidatos.append(_insight(
                'lugares',
                'lugar_duracion',
                '📍',
                format_html(
                    'En <strong>«{}»</strong> tardas un <strong>{} % {}</strong> '
                    'que en el resto de sitios.',
                    nombre,
                    _porcentaje(diferencia),
                    _mas_o_menos(diferencia)
                ),
                peso
            ))

    if notas:

        diferencia, nombre, media = max(notas)

        if diferencia >= DIFERENCIA_MINIMA_NOTA:
            candidatos.append(_insight(
                'lugares',
                'lugar_nota',
                '🏆',
                format_html(
                    'Tu mejor nota la sacas en <strong>«{}»</strong>: '
                    '<strong>{}</strong> de media, {} más que en el resto.',
                    nombre,
                    _nota(media),
                    _nota(diferencia)
                ),
                diferencia / 5 * 100
            ))

    return candidatos


def _categorias(registros):
    """La categoría que más se aleja en nota y en duración del resto."""

    nombres = dict(Cagada.CATEGORIAS)

    candidatos = []
    duraciones = []
    notas = []

    for categoria, grupo in _agrupar(registros, 'categoria').items():

        resto = [r for r in registros if r['categoria'] != categoria]
        nombre = nombres.get(categoria, 'Categoría desconocida')

        diferencia = _comparar_duracion(grupo, resto)

        if diferencia is not None:
            duraciones.append((abs(diferencia), -categoria, nombre, diferencia))

        nota = _comparar_nota(grupo, resto)

        if nota is not None:
            notas.append((abs(nota[1]), -categoria, nombre, nota[0], nota[1]))

    if notas:

        peso, _, nombre, media, diferencia = max(notas)

        if peso >= DIFERENCIA_MINIMA_NOTA:
            candidatos.append(_insight(
                'categorias',
                'categoria_nota',
                '👍' if diferencia > 0 else '👎',
                format_html(
                    'Las de categoría <strong>«{}»</strong> son las que {} calificas: '
                    '<strong>{}</strong> de media.',
                    nombre,
                    'mejor' if diferencia > 0 else 'peor',
                    _nota(media)
                ),
                peso / 5 * 100
            ))

    if duraciones:

        peso, _, nombre, diferencia = max(duraciones)

        if peso >= DIFERENCIA_MINIMA:
            candidatos.append(_insight(
                'categorias',
                'categoria_duracion',
                '⏱️',
                format_html(
                    'Las de categoría <strong>«{}»</strong> duran un '
                    '<strong>{} % {}</strong> que el resto.',
                    nombre,
                    _porcentaje(diferencia),
                    _mas_o_menos(diferencia)
                ),
                peso
            ))

    return candidatos


# =========================================================
# SELECCIÓN
# =========================================================

def _elegir(candidatos):
    """
    Hasta MAXIMO_INSIGHTS: primero el más fuerte de cada familia (en el orden
    de ORDEN_FAMILIAS) y, si sobra sitio, el segundo de cada una.
    """

    por_familia = {
        familia: sorted(
            (c for c in candidatos if c['familia'] == familia),
            key=lambda c: c['peso'],
            reverse=True
        )
        for familia in ORDEN_FAMILIAS
    }

    elegidos = []

    for ronda in range(max((len(lista) for lista in por_familia.values()), default=0)):
        for familia in ORDEN_FAMILIAS:
            if ronda < len(por_familia[familia]) and len(elegidos) < MAXIMO_INSIGHTS:
                elegidos.append(por_familia[familia][ronda])

    return elegidos


def registros_de(cagadas):
    """
    Una consulta: lista de registros con la fecha y la hora locales (Bogotá),
    la duración en segundos, la nota, la categoría y el lugar.
    """

    registros = []

    for fila in cagadas.values(
        'hora_inicio_cagada',
        'duracion',
        'calificacion',
        'categorizacion',
        'ubicacion_id',
        'ubicacion__nombre',
    ):
        local = timezone.localtime(fila['hora_inicio_cagada'])

        registros.append({
            'fecha': local.date(),
            'hora': local.hour,
            'segundos': (
                fila['duracion'].total_seconds()
                if fila['duracion'] is not None
                else None
            ),
            'nota': float(fila['calificacion']),
            'categoria': fila['categorizacion'],
            'lugar_id': fila['ubicacion_id'],
            'lugar': fila['ubicacion__nombre'],
        })

    return registros


def candidatos(registros, hoy):
    """Todas las frases que cumplen sus umbrales, antes de elegir."""

    if not registros:
        return []

    return (
        _tendencia(registros, hoy)
        + _tiempo(registros)
        + _lugares(registros)
        + _categorias(registros)
    )


def generar_insights(cagadas, hoy=None):
    """
    {'insights': [...], 'faltan': n}. `faltan` son las cagadas que faltan para
    llegar a MINIMO_CAGADAS (0 si ya hay suficientes). Una consulta.
    """

    if hoy is None:
        hoy = timezone.localdate()

    registros = registros_de(cagadas)

    if len(registros) < MINIMO_CAGADAS:
        return {
            'insights': [],
            'faltan': MINIMO_CAGADAS - len(registros),
        }

    return {
        'insights': _elegir(candidatos(registros, hoy)),
        'faltan': 0,
    }
