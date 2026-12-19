"""
Familias de color para filtrar el historial.

El color se elige con un <input type="color"> libre, así que casi nunca se
repite exacto: se agrupa por familia según el tono (HSL).
"""

import colorsys


# valor → (nombre en el filtro, color de muestra)
FAMILIAS_COLOR = {
    'marron': ('Marrón', '#6f3d14'),
    'amarillo': ('Amarillo o naranja', '#d9a21b'),
    'verde': ('Verde', '#556b2f'),
    'rojo': ('Rojo', '#c0392b'),
    'negro': ('Negro', '#1e1a17'),
    'claro': ('Claro o gris', '#b8b0a2'),
    'otro': ('Otro (azul, morado…)', '#6b5b95'),
}


def familia_color(hexa):

    """Devuelve la clave de FAMILIAS_COLOR para un color #RRGGBB (None si no es válido)."""

    try:
        rojo, verde, azul = (
            int(hexa[i:i + 2], 16) / 255
            for i in (1, 3, 5)
        )
    except (TypeError, ValueError):
        return None

    tono, luz, saturacion = colorsys.rgb_to_hls(
        rojo,
        verde,
        azul
    )

    tono *= 360

    # Casi negro, o grises
    if luz < 0.12:
        return 'negro'

    if saturacion < 0.15:
        return 'claro' if luz >= 0.5 else 'negro'

    # Rojos: vivos → rojo; apagados u oscuros → marrón rojizo
    if tono < 15 or tono >= 330:
        if saturacion >= 0.5 and luz >= 0.35:
            return 'rojo'
        return 'marron'

    # Naranjas y ocres: claros → amarillo; oscuros → marrón
    if tono < 45:
        return 'amarillo' if luz >= 0.45 else 'marron'

    # Amarillos: oscuros (oliva) → verde
    if tono < 70:
        return 'verde' if luz < 0.3 else 'amarillo'

    if tono < 180:
        return 'verde'

    return 'otro'
