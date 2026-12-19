"""
Cronómetro de la cagada con las horas del servidor.

Al pulsar «Iniciar» y «Terminar», cagadas.js avisa al servidor (POST) y es
el servidor quien apunta la hora con su propio reloj, en la sesión del
usuario. Así las horas no dependen del reloj del celular ni se pueden
escribir a mano. Al registrar, la vista toma las horas de aquí.

En la sesión se guarda {'inicio': ISO, 'final': ISO o None}. Sobrevive a
las recargas y al desvío a «Añadir nueva ubicación»; se borra al reiniciar,
al registrar y al cerrar sesión (el logout vacía la sesión).
"""

from datetime import datetime

from django.utils import timezone


CLAVE_SESION = 'cronometro'


def _ahora():
    """Hora del servidor redondeada al segundo (como las guardaba el cronómetro)."""

    return timezone.now().replace(microsecond=0)


def _fecha(texto):
    """datetime con zona a partir de un ISO guardado; None si no vale."""

    if not texto:
        return None

    try:
        fecha = datetime.fromisoformat(texto)
    except (TypeError, ValueError):
        return None

    if timezone.is_naive(fecha):
        return None

    return fecha


def leer(session):
    """
    {'inicio': datetime o None, 'final': datetime o None}.
    Un valor roto en la sesión se borra y cuenta como «sin iniciar».
    """

    vacio = {
        'inicio': None,
        'final': None,
    }

    datos = session.get(CLAVE_SESION)

    if not isinstance(datos, dict):
        if datos is not None:
            reiniciar(session)
        return vacio

    inicio = _fecha(datos.get('inicio'))
    final = _fecha(datos.get('final'))

    valido = (
        inicio is not None
        and (
            datos.get('final') is None
            or (final is not None and final > inicio)
        )
    )

    if not valido:
        reiniciar(session)
        return vacio

    return {
        'inicio': inicio,
        'final': final,
    }


def _guardar(session, inicio, final):

    session[CLAVE_SESION] = {
        'inicio': inicio.isoformat(),
        'final': final.isoformat() if final else None,
    }


def iniciar(session, ahora=None):
    """
    Apunta la hora de inicio. Si ya hay una cagada en curso o terminada,
    no la toca (un doble toque no reinicia el cronómetro).
    """

    estado = leer(session)

    if estado['inicio'] is not None:
        return estado

    inicio = ahora or _ahora()

    _guardar(session, inicio, None)

    return {
        'inicio': inicio,
        'final': None,
    }


def terminar(session, ahora=None):
    """
    Apunta la hora final. None si no se había iniciado. Si ya estaba
    terminada, se queda con la primera hora final.
    """

    estado = leer(session)

    if estado['inicio'] is None:
        return None

    if estado['final'] is not None:
        return estado

    final = ahora or _ahora()

    # Dos toques en el mismo segundo: el final tiene que ser posterior
    if final <= estado['inicio']:
        return estado

    _guardar(session, estado['inicio'], final)

    return {
        'inicio': estado['inicio'],
        'final': final,
    }


def reiniciar(session):
    """Borra el cronómetro de la sesión."""

    session.pop(CLAVE_SESION, None)


def a_json(estado, ahora=None):
    """
    Estado para cagadas.js. `ahora` (hora del servidor) sirve para que el
    temporizador de la pantalla corrija el desfase del reloj del celular.
    """

    def iso(fecha):
        return fecha.isoformat() if fecha else None

    return {
        'inicio': iso(estado['inicio']),
        'final': iso(estado['final']),
        'ahora': iso(ahora or timezone.now()),
    }