from django import forms

from configuracion.models import Moneda, TarifaRango
from nucleo.formularios import CampoImporte, FormularioBase, ModeloBase
from nucleo.validadores import nif_valido, telefono_valido
from usuarios.models import Usuario

from .models import SECTORES, Cliente, ContactoCliente, ExcepcionComercial


class ClienteForm(ModeloBase):
    etiquetas = forms.CharField(label='Etiquetas', required=False, widget=forms.TextInput(attrs={'placeholder': 'Separadas por comas'}))
    motivo_nif_repetido = forms.CharField(label='Motivo para repetir el NIF', required=False)

    class Meta:
        model = Cliente
        fields = ['razon_social', 'nombre_comercial', 'nif', 'direccion_fiscal', 'codigo_postal', 'ciudad', 'provincia', 'pais',
                  'moneda', 'idioma', 'sector', 'tarifa_rango', 'responsable', 'bloqueado']
        labels = {'razon_social': 'Razón social', 'nombre_comercial': 'Nombre comercial', 'direccion_fiscal': 'Dirección',
                  'codigo_postal': 'Código postal', 'tarifa_rango': 'Rango de facturación', 'bloqueado': 'Bloqueado administrativamente',
                  'provincia': 'Provincia (opcional)'}
        widgets = {'razon_social': forms.TextInput(attrs={'placeholder': 'Nombre de la empresa'}),
                   'nif': forms.TextInput(attrs={'placeholder': 'B00000000'}),
                   'direccion_fiscal': forms.TextInput(attrs={'placeholder': 'Calle y número'})}

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.fields['sector'] = forms.ChoiceField(label='Sector', choices=[('', 'Elige un sector')] + [(s, s) for s in SECTORES])
        if self.instance.pk and self.instance.sector and self.instance.sector not in SECTORES:
            self.fields['sector'].choices += [(self.instance.sector, self.instance.sector)]
        self.fields['moneda'] = forms.ChoiceField(label='Moneda', choices=[(m.codigo, f'{m.codigo} · {m.nombre}') for m in Moneda.objects.filter(activa=True)] or [('EUR', 'EUR')])
        self.fields['tarifa_rango'].queryset = TarifaRango.objects.all()
        self.fields['tarifa_rango'].label_from_instance = lambda t: f'{t.nombre} · {t.descripcion}'
        self.fields['tarifa_rango'].empty_label = 'Elige un rango'
        self.fields['responsable'].queryset = Usuario.objects.filter(activo=True)
        self.fields['responsable'].empty_label = 'Sin responsable'
        self.fields['direccion_fiscal'].required = False
        if self.instance.pk:
            self.fields['etiquetas'].initial = ', '.join(self.instance.etiquetas_lista)
            # El rango solo cambia con la revisión anual
            self.fields['tarifa_rango'].disabled = True
        if not (usuario and usuario.es_admin):
            self.fields['responsable'].disabled = True
            self.fields['bloqueado'].disabled = True

    def clean_nif(self):
        return self.cleaned_data['nif'].upper().replace(' ', '').replace('-', '')

    def clean(self):
        d = super().clean()
        nif, pais = d.get('nif'), d.get('pais')
        if nif and pais and not nif_valido(nif, pais):
            self.add_error('nif', 'El NIF no tiene un formato válido para el país elegido.')
        return d


class ContactoForm(ModeloBase):
    class Meta:
        model = ContactoCliente
        fields = ['nombre', 'cargo', 'email', 'telefono', 'funcion', 'idioma', 'recibe_email', 'consiente_whatsapp', 'activo']
        labels = {'recibe_email': 'Recibe facturas por email', 'consiente_whatsapp': 'Consiente recibir WhatsApp',
                  'funcion': 'Función', 'activo': 'Contacto activo'}
        widgets = {'telefono': forms.TextInput(attrs={'placeholder': '+34 600 000 000'})}

    def clean(self):
        d = super().clean()
        if d.get('consiente_whatsapp') and not telefono_valido(d.get('telefono')):
            self.add_error('telefono', 'Para WhatsApp hace falta un número con prefijo internacional (+34…).')
        if d.get('recibe_email') and not d.get('email'):
            self.add_error('email', 'Indica el email o desmarca «Recibe facturas por email».')
        if d.get('funcion') == 'FACTURACION' and not d.get('email'):
            self.add_error('email', 'El contacto de facturación necesita un email.')
        return d


class ContactoAltaForm(FormularioBase):
    nombre = forms.CharField(label='Nombre', required=False, widget=forms.TextInput(attrs={'placeholder': 'Nombre y apellidos'}))
    email = forms.EmailField(label='Email', required=False, widget=forms.EmailInput(attrs={'placeholder': 'facturas@empresa.com'}))
    telefono = forms.CharField(label='Teléfono', required=False, widget=forms.TextInput(attrs={'placeholder': '+34'}))
    idioma = forms.ChoiceField(label='Idioma', choices=[('es', 'Español'), ('en', 'Inglés')])
    recibe_email = forms.BooleanField(label='Email', required=False, initial=True)
    consiente_whatsapp = forms.BooleanField(label='WhatsApp', required=False)

    def clean(self):
        d = super().clean()
        if d.get('consiente_whatsapp') and not telefono_valido(d.get('telefono')):
            self.add_error('telefono', 'Para WhatsApp hace falta un número con prefijo internacional.')
        return d


class PausaForm(FormularioBase):
    desde = forms.DateField(label='Desde')
    reactivar = forms.DateField(label='Reactivar el', required=False, help_text='Déjalo vacío si no se conoce')
    motivo = forms.CharField(label='Motivo', widget=forms.Textarea)
    aviso = forms.ChoiceField(label='Recordar al responsable', choices=[('0', 'El día de reactivación'), ('7', 'Una semana antes')],
                              widget=forms.RadioSelect, initial='0')


class ExcepcionForm(FormularioBase):
    tipo = forms.ChoiceField(label='Tipo', choices=[(k, v) for k, v in ExcepcionComercial.Tipo.choices if k != 'NO_PRORRATEAR'],
                             widget=forms.RadioSelect, initial='DESCUENTO')
    valor = CampoImporte(label='Descuento (%)', required=False, minimo=0)
    desde = forms.DateField(label='Desde')
    hasta = forms.DateField(label='Hasta')
    motivo = forms.CharField(label='Motivo', widget=forms.Textarea)


class BajaForm(FormularioBase):
    MOTIVOS = ['Cierre del negocio', 'Cambio de proveedor', 'Precio', 'Insatisfacción con el servicio', 'Otro']
    fecha = forms.DateField(label='Fecha efectiva')
    motivo = forms.ChoiceField(label='Motivo', choices=[(m, m) for m in MOTIVOS])
    comentario = forms.CharField(label='Comentario', required=False, widget=forms.Textarea)


class RecurrenteForm(FormularioBase):
    fecha_inicio = forms.DateField(label='Fecha de inicio')
    plan = forms.ChoiceField(label='Plan', choices=[('Pro', 'Pro mensual'), ('Básico', 'Básico mensual'), ('Empresa', 'Empresa mensual')])
    dia_vencimiento = forms.IntegerField(label='Vencimiento pactado (día del mes)', min_value=1, max_value=28)
    no_prorratear = forms.BooleanField(label='No prorratear el primer mes (necesita aprobación)', required=False)


class RevisionForm(FormularioBase):
    FUENTES = ['Cuentas anuales', 'Declaración del cliente', 'Registro Mercantil', 'Fuente simulada']
    facturacion = CampoImporte(label='Facturación anual nueva (€)', minimo=0, required=False)
    fuente = forms.ChoiceField(label='Fuente', choices=[(f, f) for f in FUENTES])
    fecha_dato = forms.DateField(label='Fecha del dato')
    fecha_efecto = forms.DateField(label='Fecha de efecto')
    motivo_correccion = forms.CharField(label='Motivo de la corrección (si corrige una revisión anterior)', required=False)
