from datetime import timedelta

from django import forms
from django.utils import timezone

from .colores import FAMILIAS_COLOR
from .models import Cagada
from apps.ubicaciones.models import Ubicacion


# Límites para validar las horas que envía el cronómetro
DURACION_MAXIMA = timedelta(hours=2)

# Margen por si el reloj del dispositivo va un poco adelantado
TOLERANCIA_RELOJ = timedelta(minutes=2)

# Tiempo máximo entre terminar la cagada y registrarla
ANTIGUEDAD_MAXIMA = timedelta(hours=1)

# La consistencia es opcional: la opción vacía va al final y dice qué significa
OPCIONES_CONSISTENCIA = Cagada.CONSISTENCIAS + [('', '🤷 No me fijé')]


class CagadaForm(forms.ModelForm):

    class Meta:
        model = Cagada

        fields = (
            'ubicacion',
            'hora_inicio_cagada',
            'hora_final_cagada',
            'calificacion',
            'categorizacion',
            'consistencia',
            'color',
            'observaciones',
            'visible_para_otros',
        )

        labels = {
            'ubicacion': 'Ubicación',
            'hora_inicio_cagada': 'Hora de inicio',
            'hora_final_cagada': 'Hora final',
            'calificacion': 'Calificación',
            'categorizacion': 'Categorización',
            'consistencia': '¿Cómo salió?',
            'color': 'Color',
            'observaciones': 'Observaciones',
            'visible_para_otros': 'Visible para otros usuarios',
        }

        widgets = {
            'hora_inicio_cagada': forms.HiddenInput(),

            'hora_final_cagada': forms.HiddenInput(),

            'color': forms.TextInput(
                attrs={
                    'type': 'color'
                }
            ),

            'calificacion': forms.NumberInput(
                attrs={
                    'min': '0',
                    'max': '5',
                    'step': '0.1',
                }
            ),
            
            'consistencia': forms.RadioSelect(),

            'observaciones': forms.Textarea(
                attrs={
                    'rows': 4
                }
            ),
        }

    def __init__(self, *args, **kwargs):

        usuario = kwargs.pop('usuario', None)

        super().__init__(*args, **kwargs)

        self.fields['consistencia'].choices = OPCIONES_CONSISTENCIA

        if usuario is not None:

            self.fields['ubicacion'].queryset = (
                Ubicacion.objects.filter(
                    usuario=usuario
                )
            )

    def clean(self):

        cleaned_data = super().clean()

        hora_inicio = cleaned_data.get(
            'hora_inicio_cagada'
        )

        hora_final = cleaned_data.get(
            'hora_final_cagada'
        )

        if not hora_inicio:
            raise forms.ValidationError(
                'Debes iniciar la cagada antes de registrarla.'
            )

        if not hora_final:
            raise forms.ValidationError(
                'Debes terminar la cagada antes de registrarla.'
            )

        if hora_final <= hora_inicio:
            raise forms.ValidationError(
                'La hora final debe ser posterior a la hora de inicio.'
            )

        ahora = timezone.now()

        if hora_final > ahora + TOLERANCIA_RELOJ:
            raise forms.ValidationError(
                'La hora final no puede estar en el futuro.'
            )

        if hora_final - hora_inicio > DURACION_MAXIMA:
            raise forms.ValidationError(
                'La duración no puede superar las 2 horas.'
            )

        if ahora - hora_final > ANTIGUEDAD_MAXIMA:
            raise forms.ValidationError(
                'Esta cagada terminó hace demasiado tiempo. '
                'Reinicia el cronómetro y vuelve a registrarla.'
            )

        return cleaned_data

        
class EditarCagadaForm(forms.ModelForm):

    class Meta:
        model = Cagada

        fields = (
            'ubicacion',
            'calificacion',
            'categorizacion',
            'consistencia',
            'color',
            'observaciones',
            'visible_para_otros',
        )

        labels = {
            'ubicacion': 'Ubicación',
            'calificacion': 'Calificación',
            'categorizacion': 'Categorización',
            'consistencia': '¿Cómo salió?',
            'color': 'Color',
            'observaciones': 'Observaciones',
            'visible_para_otros': (
                'Visible para otros usuarios'
            ),
        }

        widgets = {
            'color': forms.TextInput(
                attrs={
                    'type': 'color'
                }
            ),

            'consistencia': forms.RadioSelect(),

            'observaciones': forms.Textarea(
                attrs={
                    'rows': 4
                }
            ),
        }

    def __init__(self, *args, **kwargs):

        usuario = kwargs.pop(
            'usuario',
            None
        )

        super().__init__(
            *args,
            **kwargs
        )

        self.fields['consistencia'].choices = OPCIONES_CONSISTENCIA

        if usuario is not None:

            self.fields['ubicacion'].queryset = (
                Ubicacion.objects.filter(
                    usuario=usuario
                )
            )

class HistorialFiltroForm(forms.Form):

    """Filtros del historial (GET). Un valor no válido se ignora, no da error."""

    VISIBILIDADES = [
        ('', 'Todas'),
        ('publicas', '🌍 Públicas'),
        ('privadas', '🔒 Privadas'),
    ]

    buscar = forms.CharField(
        required=False,
        max_length=100,
        label='Buscar',
        widget=forms.TextInput(
            attrs={
                'type': 'search',
                'placeholder': 'Observaciones o lugar',
            }
        )
    )

    categoria = forms.TypedChoiceField(
        required=False,
        label='Categoría',
        choices=[('', 'Todas')] + Cagada.CATEGORIAS,
        coerce=int,
        empty_value=None
    )

    color = forms.ChoiceField(
        required=False,
        label='Color',
        choices=[('', 'Todos')] + [
            (valor, nombre)
            for valor, (nombre, _) in FAMILIAS_COLOR.items()
        ]
    )

    visibilidad = forms.ChoiceField(
        required=False,
        label='Visibilidad',
        choices=VISIBILIDADES
    )

    favoritas = forms.BooleanField(
        required=False,
        label='⭐ Solo favoritas'
    )
