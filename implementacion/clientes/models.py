"""Bloque 3 · Clientes y suscripciones (CLIENTE, CONTACTO_CLIENTE, CLIENTE_ETIQUETA, FAVORITO,
REVISION_RANGO, SUSCRIPCION, EXCEPCION_COMERCIAL)."""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from nucleo.dinero import CERO, redondear
from nucleo.fechas import dias_mes, hoy, primer_dia, ultimo_dia

PAISES = [('ES', 'España'), ('PT', 'Portugal'), ('FR', 'Francia'), ('DE', 'Alemania'), ('IT', 'Italia'),
          ('GB', 'Reino Unido'), ('IE', 'Irlanda'), ('NL', 'Países Bajos'), ('US', 'Estados Unidos'),
          ('MX', 'México'), ('AR', 'Argentina'), ('CO', 'Colombia'), ('CL', 'Chile')]
SECTORES = ['Alimentación', 'Hostelería', 'Salud', 'Servicios', 'Industria', 'Construcción', 'Educación',
            'Comercio', 'Tecnología', 'Transporte']
IDIOMAS = [('es', 'Español'), ('en', 'Inglés')]


class ClienteQuerySet(models.QuerySet):
    def vigentes(self):
        return self.filter(eliminado=False)


class Cliente(models.Model):
    class Estado(models.TextChoices):
        ACTIVO = 'ACTIVO', 'Activo'
        BAJA = 'BAJA', 'Baja'

    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='clientes', db_column='id_usuario_responsable')
    tarifa_rango = models.ForeignKey('configuracion.TarifaRango', on_delete=models.PROTECT, related_name='clientes')
    nombre_comercial = models.CharField(max_length=150, blank=True)
    razon_social = models.CharField(max_length=150)
    nif = models.CharField('NIF', max_length=20, db_index=True)
    direccion_fiscal = models.CharField(max_length=200, blank=True)
    codigo_postal = models.CharField(max_length=10, blank=True)
    ciudad = models.CharField(max_length=80, blank=True)
    provincia = models.CharField(max_length=80, blank=True)
    pais = models.CharField(max_length=2, choices=PAISES, default='ES')
    moneda = models.CharField(max_length=3, default='EUR')
    idioma = models.CharField(max_length=2, choices=IDIOMAS, default='es')
    sector = models.CharField(max_length=60)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ACTIVO)
    bloqueado = models.BooleanField('Bloqueado administrativamente', default=False)
    fecha_baja = models.DateField(null=True, blank=True)
    motivo_baja = models.CharField(max_length=255, blank=True)
    eliminado = models.BooleanField(default=False)
    motivo_eliminacion = models.CharField(max_length=255, blank=True)
    motivo_nif_repetido = models.CharField(max_length=255, blank=True)
    fecha_alta = models.DateTimeField(default=timezone.now)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    objects = ClienteQuerySet.as_manager()

    class Meta:
        ordering = ['razon_social']

    def __str__(self):
        return self.nombre

    @property
    def nombre(self):
        return self.nombre_comercial or self.razon_social

    @property
    def etiquetas_lista(self):
        return [e.etiqueta for e in self.etiquetas.all()]

    @property
    def suscripcion(self):
        """La suscripción vigente (o la última, si ya no hay ninguna vigente)."""
        subs = list(self.suscripciones.all())
        vivas = [s for s in subs if s.estado != Suscripcion.Estado.CANCELADA]
        lista = vivas or subs
        return max(lista, key=lambda s: (s.fecha_inicio, s.pk)) if lista else None

    @property
    def estado_facturacion(self):
        """Estados de FR7: pendiente de activación, activo, pausado, baja solicitada, inactivo, bloqueado."""
        if self.eliminado:
            return 'Eliminado'
        if self.bloqueado:
            return 'Bloqueado'
        if self.estado == self.Estado.BAJA:
            return 'Inactivo'
        s = self.suscripcion
        if s is None:
            return 'Sin suscripción'
        if s.estado == Suscripcion.Estado.PROGRAMADA:
            return 'Programada'
        if s.estado == Suscripcion.Estado.PAUSADA:
            return 'Pausada'
        if s.fecha_fin and s.estado == Suscripcion.Estado.ACTIVA:
            return 'Baja solicitada'
        if s.estado == Suscripcion.Estado.CANCELADA:
            return 'Inactivo'
        return 'Activa'

    def contactos_facturacion(self):
        return [c for c in self.contactos.all() if c.activo and c.funcion == ContactoCliente.Funcion.FACTURACION]

    @property
    def contacto_principal(self):
        facts = self.contactos_facturacion()
        if facts:
            return facts[0]
        activos = [c for c in self.contactos.all() if c.activo]
        return activos[0] if activos else None

    def datos_fiscales_faltantes(self):
        """Datos imprescindibles para emitir facturas (FR5.2, FR14.4, FR24)."""
        faltan = []
        for campo, texto in [('razon_social', 'Razón social'), ('nif', 'NIF'), ('direccion_fiscal', 'Dirección fiscal'),
                             ('codigo_postal', 'Código postal'), ('ciudad', 'Ciudad'), ('pais', 'País')]:
            if not (getattr(self, campo) or '').strip():
                faltan.append(texto)
        if not any(c.email for c in self.contactos_facturacion()):
            faltan.append('Email del contacto de facturación')
        return faltan

    def saldo(self):
        """Saldo trazable (FR45): facturado, cobrado y pendiente, teniendo en cuenta las rectificativas."""
        from facturacion.models import Factura
        emitidas = self.facturas.filter(estado__in=Factura.ESTADOS_EMITIDOS)
        facturado = emitidas.exclude(estado=Factura.Estado.INCOBRABLE).aggregate(t=Sum('importe_total'))['t'] or CERO
        from cobros.models import Cobro
        cobrado = Cobro.objects.filter(factura__cliente=self).aggregate(t=Sum('importe'))['t'] or CERO
        pendiente = sum((f.pendiente for f in emitidas.filter(estado__in=Factura.ESTADOS_PENDIENTES)), CERO)
        return {'facturado': facturado, 'cobrado': cobrado, 'pendiente': pendiente}

    @property
    def deuda(self):
        return self.saldo()['pendiente']


class ContactoCliente(models.Model):
    class Funcion(models.TextChoices):
        FACTURACION = 'FACTURACION', 'Facturación'
        CONTRATACION = 'CONTRATACION', 'Contratación'
        COBROS = 'COBROS', 'Cobros'
        OTRA = 'OTRA', 'Otra'

    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='contactos')
    nombre = models.CharField(max_length=120)
    cargo = models.CharField(max_length=80, blank=True)
    email = models.EmailField(blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    funcion = models.CharField(max_length=12, choices=Funcion.choices, default=Funcion.FACTURACION)
    idioma = models.CharField(max_length=2, choices=IDIOMAS, default='es')
    recibe_email = models.BooleanField(default=True)
    consiente_whatsapp = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    anonimizado = models.BooleanField(default=False)

    class Meta:
        ordering = ['funcion', 'nombre']

    def __str__(self):
        return self.nombre

    @property
    def canales_texto(self):
        c = []
        if self.recibe_email and self.email:
            c.append('Email')
        if self.consiente_whatsapp and self.telefono:
            c.append('WhatsApp')
        return ' y '.join(c) or 'Ninguno'

    @property
    def iniciales(self):
        return ''.join(p[0] for p in self.nombre.split()[:2]).upper()


class ClienteEtiqueta(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='etiquetas')
    etiqueta = models.CharField(max_length=40)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['cliente', 'etiqueta'], name='etiqueta_unica')]
        ordering = ['etiqueta']

    def __str__(self):
        return self.etiqueta


class Favorito(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favoritos')
    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='favoritos')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['usuario', 'cliente'], name='favorito_unico')]


class RevisionRango(models.Model):
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name='revisiones')
    tarifa_rango_anterior = models.ForeignKey('configuracion.TarifaRango', on_delete=models.PROTECT, related_name='+', null=True)
    tarifa_rango_nueva = models.ForeignKey('configuracion.TarifaRango', on_delete=models.PROTECT, related_name='+')
    facturacion_anual = models.DecimalField(max_digits=14, decimal_places=2)
    fuente_dato = models.CharField(max_length=80)
    fecha_dato = models.DateField(null=True, blank=True)
    fecha_revision = models.DateField(default=hoy)
    fecha_efecto = models.DateField()
    cuota_anterior = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    cuota_nueva = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    motivo_correccion = models.CharField(max_length=255, blank=True)
    aplicada = models.BooleanField(default=False)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-fecha_revision', '-id']

    def __str__(self):
        return f'Revisión {self.cliente} {self.fecha_revision:%Y}'

    @property
    def cambia_rango(self):
        return self.tarifa_rango_anterior_id != self.tarifa_rango_nueva_id

    @property
    def aprobada(self):
        if not self.cambia_rango:
            return True
        s = getattr(self, 'solicitud', None)
        return bool(s and s.estado == 'APROBADA')


class Suscripcion(models.Model):
    class Estado(models.TextChoices):
        PROGRAMADA = 'PROGRAMADA', 'Programada'
        ACTIVA = 'ACTIVA', 'Activa'
        PAUSADA = 'PAUSADA', 'Pausada'
        CANCELADA = 'CANCELADA', 'Cancelada'

    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name='suscripciones')
    plan = models.CharField(max_length=60, default='Pro')
    cuota_mensual = models.DecimalField(max_digits=10, decimal_places=2)
    dia_vencimiento = models.PositiveIntegerField(default=5)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField(null=True, blank=True, help_text='Fecha efectiva de la baja')
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PROGRAMADA)
    motivo_pausa = models.CharField(max_length=255, blank=True)
    fecha_inicio_pausa = models.DateField(null=True, blank=True)
    fecha_reactivacion_prevista = models.DateField(null=True, blank=True)
    aviso_reactivacion_dias = models.PositiveIntegerField(default=0)
    motivo_baja = models.CharField(max_length=255, blank=True)
    prorrata_emitida = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_inicio']

    def __str__(self):
        return f'{self.plan} · {self.cliente}'

    def cuota_para(self, mes):
        """Cuota aplicable en un mes: la de la última revisión de rango aprobada con fecha de efecto
        anterior o igual al mes; si no hay, la acordada. Así un cambio de rango nunca reescribe
        meses anteriores (FR18.2)."""
        inicio = primer_dia(mes)
        revisiones = [r for r in self.cliente.revisiones.all()
                      if r.fecha_efecto <= inicio and r.aprobada and r.fecha_revision >= self.fecha_inicio.replace(day=1)]
        if revisiones:
            return max(revisiones, key=lambda r: (r.fecha_efecto, r.pk)).cuota_nueva
        return self.cuota_mensual

    @property
    def cuota_actual(self):
        return self.cuota_para(hoy())

    def excepciones_vigentes(self, mes):
        inicio, fin = primer_dia(mes), ultimo_dia(mes)
        return [e for e in self.excepciones.all() if e.aprobada and e.fecha_inicio <= fin and e.fecha_fin >= inicio]

    def esta_en_pausa(self, mes):
        if self.estado != self.Estado.PAUSADA or not self.fecha_inicio_pausa:
            return False
        fin_pausa = self.fecha_reactivacion_prevista
        return self.fecha_inicio_pausa <= primer_dia(mes) and (fin_pausa is None or fin_pausa > primer_dia(mes))

    def prorrateo(self, fecha_inicio=None):
        """Regla de FR14.2: días naturales reales del mes, contando el día de alta.
        Devuelve (dias, importe)."""
        f = fecha_inicio or self.fecha_inicio
        dias = dias_mes(f) - f.day + 1
        importe = redondear(self.cuota_para(f) * Decimal(dias) / Decimal(dias_mes(f)))
        return dias, importe

    def no_prorratear(self):
        return any(e.tipo == ExcepcionComercial.Tipo.NO_PRORRATEAR and e.aprobada for e in self.excepciones.all())


class ExcepcionComercial(models.Model):
    class Tipo(models.TextChoices):
        DESCUENTO = 'DESCUENTO', 'Descuento temporal'
        MES_GRATIS = 'MES_GRATIS', 'Mes gratis'
        PRECIO_PACTADO = 'PRECIO_PACTADO', 'Precio pactado'
        NO_PRORRATEAR = 'NO_PRORRATEAR', 'No prorratear el primer mes'

    suscripcion = models.ForeignKey(Suscripcion, on_delete=models.PROTECT, related_name='excepciones')
    tipo = models.CharField(max_length=16, choices=Tipo.choices)
    valor = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    motivo = models.CharField(max_length=255)
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_inicio']

    def __str__(self):
        return self.descripcion

    @property
    def aprobada(self):
        s = getattr(self, 'solicitud', None)
        return bool(s and s.estado == 'APROBADA')

    @property
    def estado_solicitud(self):
        s = getattr(self, 'solicitud', None)
        return s.get_estado_display() if s else 'Aprobada'

    @property
    def descripcion(self):
        from nucleo.dinero import formato_importe, porcentaje
        if self.tipo == self.Tipo.DESCUENTO:
            return f'Descuento del {porcentaje(self.valor)} %'
        if self.tipo == self.Tipo.PRECIO_PACTADO:
            return f'Precio pactado de {formato_importe(self.valor)}'
        return self.get_tipo_display()

    def aplicar(self, cuota):
        """Devuelve la cuota del mes tras aplicar la excepción."""
        if self.tipo == self.Tipo.DESCUENTO:
            return redondear(cuota * (Decimal(100) - (self.valor or CERO)) / Decimal(100))
        if self.tipo == self.Tipo.MES_GRATIS:
            return CERO
        if self.tipo == self.Tipo.PRECIO_PACTADO:
            return redondear(self.valor or cuota)
        return cuota


def clientes_visibles(usuario):
    """Autorización centralizada (FR3.1, FR3.2): el Usuario solo ve los clientes que tiene asignados
    o delegados temporalmente; Administrador y Superadministrador ven todos."""
    qs = Cliente.objects.vigentes()
    if usuario.es_admin:
        return qs
    h = hoy()
    return qs.filter(Q(responsable=usuario) | Q(delegaciones__sustituto=usuario, delegaciones__fecha_inicio__lte=h,
                                                   delegaciones__fecha_fin__gte=h)).distinct()
