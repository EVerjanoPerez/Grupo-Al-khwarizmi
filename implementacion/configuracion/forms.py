from django import forms

from nucleo.formularios import CampoImporte, FormularioBase, ModeloBase
from usuarios.models import AlertaCorporativa, Usuario

from .models import ConfiguracionSistema, Festivo, PlantillaMensaje


class InvitarForm(FormularioBase):
    nombre = forms.CharField(label='Nombre', widget=forms.TextInput(attrs={'placeholder': 'Nombre y apellidos'}))
    correo = forms.EmailField(label='Correo corporativo', widget=forms.EmailInput(attrs={'placeholder': 'nombre@turbineh.com'}))
    rol = forms.ChoiceField(label='Rol', choices=Usuario.Rol.choices, widget=forms.RadioSelect, initial='USUARIO')
    puede_gestionar_usuarios = forms.BooleanField(label='Puede gestionar usuarios', required=False)

    def __init__(self, *args, invitador=None, dominio='turbineh.com', **kwargs):
        super().__init__(*args, **kwargs)
        self.invitador, self.dominio = invitador, dominio
        if invitador and not invitador.es_superadmin:
            self.fields['rol'].choices = [c for c in Usuario.Rol.choices if c[0] != 'SUPERADMIN']

    def clean_correo(self):
        correo = self.cleaned_data['correo'].lower()
        if self.dominio and not correo.endswith('@' + self.dominio):
            raise forms.ValidationError(f'Solo se admiten correos @{self.dominio}.')
        if Usuario.objects.filter(correo_corporativo__iexact=correo).exists():
            raise forms.ValidationError('Ya hay un usuario con este correo.')
        return correo


class FacturacionForm(ModeloBase):
    class Meta:
        model = ConfiguracionSistema
        fields = ['serie_ordinaria', 'serie_rectificativa', 'serie_presupuesto', 'impuesto_defecto', 'moneda_base']
        labels = {'serie_ordinaria': 'Prefijo de facturas', 'serie_rectificativa': 'Prefijo de rectificativas',
                  'serie_presupuesto': 'Prefijo de presupuestos', 'impuesto_defecto': 'IVA por defecto (%)', 'moneda_base': 'Moneda base'}


class UmbralesForm(ModeloBase):
    class Meta:
        model = ConfiguracionSistema
        fields = ['umbral_aprobacion_inferior', 'umbral_aprobacion_superior', 'descuento_maximo_sin_aprobacion',
                  'umbral_importe_anomalo', 'deteccion_anomalias']

    def clean(self):
        d = super().clean()
        if d.get('umbral_aprobacion_inferior') and d.get('umbral_aprobacion_superior') and \
                d['umbral_aprobacion_superior'] <= d['umbral_aprobacion_inferior']:
            self.add_error('umbral_aprobacion_superior', 'Debe ser mayor que el umbral del administrador.')
        return d


class PlazosForm(ModeloBase):
    class Meta:
        model = ConfiguracionSistema
        fields = ['plazo_pago_defecto', 'hora_envios', 'dia_primer_recordatorio', 'dia_segundo_recordatorio',
                  'dias_entre_recordatorios', 'recordatorios_whatsapp', 'mes_revision_anual']
        widgets = {'hora_envios': forms.TimeInput(attrs={'type': 'time'}, format='%H:%M')}

    def clean(self):
        d = super().clean()
        if d.get('dia_primer_recordatorio') and d.get('dia_segundo_recordatorio') and \
                d['dia_primer_recordatorio'] >= d['dia_segundo_recordatorio']:
            self.add_error('dia_segundo_recordatorio', 'El segundo recordatorio debe ir después del primero.')
        if d.get('dias_entre_recordatorios') == 0:
            self.add_error('dias_entre_recordatorios', 'Debe ser al menos 1 día.')
        if d.get('mes_revision_anual') and not 1 <= d['mes_revision_anual'] <= 12:
            self.add_error('mes_revision_anual', 'Indica un mes del 1 al 12.')
        return d


class EmisorForm(ModeloBase):
    class Meta:
        model = ConfiguracionSistema
        fields = ['emisor_razon_social', 'emisor_nif', 'emisor_direccion', 'emisor_codigo_postal', 'emisor_ciudad', 'emisor_pais',
                  'emisor_iban', 'emisor_email', 'soporte_email', 'soporte_telefono', 'soporte_horario', 'dominio_correo']
        labels = {'emisor_razon_social': 'Razón social', 'emisor_nif': 'CIF', 'emisor_direccion': 'Dirección',
                  'emisor_codigo_postal': 'Código postal', 'emisor_ciudad': 'Ciudad', 'emisor_pais': 'País', 'emisor_iban': 'IBAN',
                  'emisor_email': 'Email de facturación', 'soporte_email': 'Email de soporte', 'soporte_telefono': 'Teléfono',
                  'soporte_horario': 'Horario', 'dominio_correo': 'Dominio de correo del equipo'}


class CopiasForm(ModeloBase):
    class Meta:
        model = ConfiguracionSistema
        fields = ['periodicidad_copias', 'copias_conservar_dias', 'informes_conservar_dias']


class PlantillaForm(ModeloBase):
    class Meta:
        model = PlantillaMensaje
        fields = ['asunto', 'cuerpo']
        widgets = {'cuerpo': forms.Textarea(attrs={'rows': 6})}


class FestivoForm(ModeloBase):
    class Meta:
        model = Festivo
        fields = ['fecha', 'descripcion']
        labels = {'descripcion': 'Descripción'}


class AlertaForm(ModeloBase):
    canales = forms.MultipleChoiceField(label='Por', choices=[('INTERNO', 'App'), ('EMAIL', 'Email'), ('WHATSAPP', 'WhatsApp')],
                                        widget=forms.CheckboxSelectMultiple, initial=['INTERNO', 'EMAIL'])
    valor_umbral = CampoImporte(label='Valor (días, € o número de fallos)', minimo=0)

    class Meta:
        model = AlertaCorporativa
        fields = ['nombre', 'condicion', 'valor_umbral', 'destinatarios', 'canales']
        labels = {'condicion': 'Cuando', 'destinatarios': 'Avisar a'}
        widgets = {'destinatarios': forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['destinatarios'].queryset = Usuario.objects.filter(activo=True)
