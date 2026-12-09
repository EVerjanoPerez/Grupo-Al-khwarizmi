"""Utilidades de formularios con el estilo de la interfaz."""
from django import forms

from nucleo.dinero import a_decimal


class Fecha(forms.DateInput):
    input_type = 'date'

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format='%Y-%m-%d')


class CampoImporte(forms.CharField):
    """Acepta importes en formato español («1.234,56», «20 %») y devuelve Decimal."""

    def __init__(self, *args, minimo=None, maximo=None, **kwargs):
        self.minimo, self.maximo = minimo, maximo
        kwargs.setdefault('widget', forms.TextInput(attrs={'inputmode': 'decimal'}))
        super().__init__(*args, **kwargs)

    def to_python(self, value):
        value = super().to_python(value)
        if value in self.empty_values:
            return None
        d = a_decimal(value, None)
        if d is None:
            raise forms.ValidationError('Escribe un número válido.')
        if self.minimo is not None and d < self.minimo:
            raise forms.ValidationError(f'Debe ser como mínimo {self.minimo}.')
        if self.maximo is not None and d > self.maximo:
            raise forms.ValidationError(f'Debe ser como máximo {self.maximo}.')
        return d

    def prepare_value(self, value):
        from decimal import Decimal
        if isinstance(value, Decimal):
            from nucleo.dinero import formato_numero
            return formato_numero(value, 2).replace('.', '') if value % 1 else formato_numero(value, 0).replace('.', '')
        return value


class FormularioBase(forms.Form):
    required_css_class = 'obligatorio'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo, forms.DateField):
                campo.widget = Fecha()
            if isinstance(campo.widget, forms.Textarea):
                campo.widget.attrs.setdefault('rows', 3)


class ModeloBase(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo, forms.DateField):
                campo.widget = Fecha()
            if isinstance(campo.widget, forms.Textarea):
                campo.widget.attrs.setdefault('rows', 3)
