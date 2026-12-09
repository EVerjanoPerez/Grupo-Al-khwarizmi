from django import forms
from django.contrib.auth import password_validation

from nucleo.formularios import FormularioBase

from .models import Usuario


class AccesoForm(FormularioBase):
    correo = forms.EmailField(label='Correo corporativo', widget=forms.EmailInput(attrs={'autocomplete': 'username', 'autofocus': True,
                                                                                         'placeholder': 'nombre@turbineh.com'}))
    password = forms.CharField(label='Contraseña', widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))


class RecuperarForm(FormularioBase):
    correo = forms.EmailField(label='Correo corporativo', widget=forms.EmailInput(attrs={'autofocus': True}))


class NuevaContrasenaForm(FormularioBase):
    password1 = forms.CharField(label='Nueva contraseña', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    password2 = forms.CharField(label='Repite la contraseña', widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    def __init__(self, usuario, *args, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean(self):
        d = super().clean()
        if d.get('password1') and d.get('password1') != d.get('password2'):
            self.add_error('password2', 'Las contraseñas no coinciden.')
        elif d.get('password1'):
            try:
                password_validation.validate_password(d['password1'], self.usuario)
            except forms.ValidationError as e:
                self.add_error('password1', e)
        return d


class CuentaForm(forms.ModelForm):
    actual = forms.CharField(label='Contraseña actual', required=False, widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))
    nueva = forms.CharField(label='Nueva contraseña', required=False, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password', 'placeholder': 'Mínimo 12 caracteres'}))

    class Meta:
        model = Usuario
        fields = ['nombre', 'idioma', 'telefono']
        labels = {'telefono': 'Teléfono (para WhatsApp)'}

    def clean(self):
        d = super().clean()
        if d.get('nueva'):
            if not self.instance.check_password(d.get('actual') or ''):
                self.add_error('actual', 'La contraseña actual no es correcta.')
            else:
                try:
                    password_validation.validate_password(d['nueva'], self.instance)
                except forms.ValidationError as e:
                    self.add_error('nueva', e)
        return d
