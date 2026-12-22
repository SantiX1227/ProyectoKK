from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import Usuario


class FechaNacimientoMixin:
    """
    Limita la fecha de nacimiento a hoy como máximo:
    en el calendario (atributo max) y en el servidor.
    """

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        if 'fecha_nacimiento' in self.fields:

            self.fields['fecha_nacimiento'].widget.attrs['max'] = (
                timezone.localdate().isoformat()
            )

    def clean_fecha_nacimiento(self):

        fecha = self.cleaned_data.get(
            'fecha_nacimiento'
        )

        if fecha and fecha > timezone.localdate():
            raise forms.ValidationError(
                'La fecha de nacimiento no puede ser posterior a hoy.'
            )

        return fecha


class EmailUnicoMixin:
    """
    El login busca el correo sin distinguir mayúsculas (email__iexact),
    así que «Ana@x.com» y «ana@x.com» deben contar como el mismo correo.
    """

    def clean_email(self):

        email = self.cleaned_data.get(
            'email'
        )

        repetido = (
            Usuario.objects
            .filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        )

        if email and repetido:
            raise forms.ValidationError(
                'Ya existe una cuenta con este correo.'
            )

        return email


class RegistroUsuarioForm(EmailUnicoMixin, FechaNacimientoMixin, UserCreationForm):

    email = forms.EmailField(
        required=True
    )

    codigo_invitacion = forms.CharField(
        max_length=100,
        widget=forms.TextInput(
            attrs={
                'autocomplete': 'off',
                'autocapitalize': 'none',
                'spellcheck': 'false',
            }
        )
    )
    class Meta:
        model = Usuario

        fields = (
            'username',
            'email',
            'first_name',
            'last_name',
            'fecha_nacimiento',
            'foto',
            'password1',
            'password2',
        )

        widgets = {
            'fecha_nacimiento': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'type': 'date'
                }
            ),
        }
    
    def clean_codigo_invitacion(self):

        codigo = self.cleaned_data['codigo_invitacion']

        # Sin distinguir mayúsculas: el teclado del celular
        # suele poner la primera letra en mayúscula
        if codigo.casefold() != settings.CODIGO_INVITACION.casefold():
            raise forms.ValidationError(
                'Ese código no es. Pídeselo al amo de la mierda.'
            )

        return codigo
    
class PerfilUsuarioForm(EmailUnicoMixin, FechaNacimientoMixin, forms.ModelForm):

    class Meta:
        model = Usuario

        fields = (
            'username',
            'email',
            'first_name',
            'last_name',
            'fecha_nacimiento',
            'foto',
        )

        labels = {
            'username': 'Nombre de usuario',
            'email': 'Correo electrónico',
            'first_name': 'Nombre',
            'last_name': 'Apellido',
            'fecha_nacimiento': 'Fecha de nacimiento',
            'foto': 'Foto de perfil',
        }

        widgets = {
            'fecha_nacimiento': forms.DateInput(
                format='%Y-%m-%d',
                attrs={
                    'type': 'date'
                }
            ),
        }