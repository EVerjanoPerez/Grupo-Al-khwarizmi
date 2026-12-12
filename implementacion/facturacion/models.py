"""Bloque 4 · Facturación, presupuestos y aprobaciones (PRODUCTO_CATALOGO, PRESUPUESTO, FACTURA,
LINEA_FACTURA, ENVIO, SOLICITUD_APROBACION)."""
from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from nucleo.dinero import CERO, calcular_linea
from nucleo.fechas import hoy

from .estados import ESTADOS


class ProductoCatalogo(models.Model):
    nombre = models.CharField(max_length=150)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=2)
    porcentaje_impuesto = models.DecimalField(max_digits=5, decimal_places=2, default=21)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


def ruta_pdf(instancia, nombre):
    return f'facturas/{timezone.now():%Y/%m}/{nombre}'


def ruta_evidencia(instancia, nombre):
    return f'presupuestos/{timezone.now():%Y/%m}/{timezone.now():%d%H%M%S}_{nombre}'


class DocumentoConLineas(models.Model):
    """Comportamiento común de facturas y presupuestos (las dos tienen LINEA_FACTURA)."""

    class Meta:
        abstract = True

    def lineas_ordenadas(self):
        return list(self.lineas.all().order_by('orden', 'id'))

    def totales(self):
        base = cuota = CERO
        por_tipo = {}
        for linea in self.lineas_ordenadas():
            b, c, _ = linea.importes
            base += b
            cuota += c
            por_tipo.setdefault(linea.porcentaje_impuesto, [CERO, CERO])
            por_tipo[linea.porcentaje_impuesto][0] += b
            por_tipo[linea.porcentaje_impuesto][1] += c
        return {'base': base, 'impuestos': cuota, 'total': base + cuota,
                'desglose': sorted(((t, v[0], v[1]) for t, v in por_tipo.items()), key=lambda x: -x[0])}


class Presupuesto(DocumentoConLineas):
    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Borrador'
        ENVIADO = 'ENVIADO', 'Enviado al cliente'
        ACEPTADO = 'ACEPTADO', 'Aceptado'
        RECHAZADO = 'RECHAZADO', 'Rechazado'

    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, related_name='presupuestos')
    factura = models.OneToOneField('Factura', on_delete=models.PROTECT, null=True, blank=True, related_name='presupuesto_origen')
    serie = models.CharField(max_length=10)
    numero = models.PositiveIntegerField()
    fecha_creacion = models.DateField(default=hoy)
    valido_hasta = models.DateField(null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    moneda = models.CharField(max_length=3, default='EUR')
    notas = models.TextField(blank=True)
    evidencia = models.FileField(upload_to=ruta_evidencia, blank=True, db_column='ruta_evidencia')
    fecha_envio = models.DateField(null=True, blank=True)
    fecha_respuesta = models.DateField(null=True, blank=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='+')

    class Meta:
        ordering = ['-serie', '-numero']
        constraints = [models.UniqueConstraint(fields=['serie', 'numero'], name='presupuesto_numero_unico')]

    def __str__(self):
        return self.numero_completo

    @property
    def numero_completo(self):
        return f'{self.serie}-{self.numero:04d}'

    @property
    def total(self):
        return self.totales()['total']


class Factura(DocumentoConLineas):
    class Tipo(models.TextChoices):
        PUNTUAL = 'PUNTUAL', 'Puntual'
        RECURRENTE = 'RECURRENTE', 'Recurrente'
        RECTIFICATIVA = 'RECTIFICATIVA', 'Rectificativa'

    class Estado(models.TextChoices):
        BORRADOR = 'BORRADOR', 'Borrador'
        PENDIENTE_APROBACION = 'PENDIENTE_APROBACION', 'Pendiente de aprobación'
        EMITIDA = 'EMITIDA', 'Emitida'
        PAGADA = 'PAGADA', 'Pagada'
        VENCIDA = 'VENCIDA', 'Vencida'
        RECTIFICADA = 'RECTIFICADA', 'Rectificada'
        ANULADA = 'ANULADA', 'Anulada'
        INCOBRABLE = 'INCOBRABLE', 'Incobrable'

    ESTADOS_EMITIDOS = ['EMITIDA', 'PAGADA', 'VENCIDA', 'RECTIFICADA', 'INCOBRABLE']
    ESTADOS_PENDIENTES = ['EMITIDA', 'VENCIDA']

    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, related_name='facturas')
    suscripcion = models.ForeignKey('clientes.Suscripcion', on_delete=models.PROTECT, null=True, blank=True, related_name='facturas')
    factura_original = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='rectificativas')
    serie = models.CharField(max_length=10, blank=True)
    numero = models.PositiveIntegerField(null=True, blank=True)
    tipo = models.CharField(max_length=14, choices=Tipo.choices, default=Tipo.PUNTUAL)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.BORRADOR, db_index=True)
    fecha = models.DateField('Fecha', default=hoy)
    fecha_emision = models.DateField(null=True, blank=True)
    fecha_vencimiento = models.DateField(null=True, blank=True)
    mes_facturado = models.CharField(max_length=7, blank=True)
    moneda = models.CharField(max_length=3, default='EUR')
    idioma = models.CharField(max_length=2, default='es')
    centro_coste = models.CharField(max_length=80, blank=True)
    base_imponible = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_impuestos = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    importe_total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    pdf = models.FileField(upload_to=ruta_pdf, blank=True, db_column='ruta_pdf')
    motivo = models.CharField(max_length=255, blank=True, help_text='Motivo de la rectificativa, anulación o incobrable')
    notas = models.TextField(blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha', '-numero', '-id']
        constraints = [
            # Numeración correlativa y única dentro de cada serie (FR25)
            models.UniqueConstraint(fields=['serie', 'numero'], condition=Q(numero__isnull=False), name='factura_numero_unico'),
            # Nunca se factura dos veces el mismo mes de una suscripción (CU-29, NFR10)
            models.UniqueConstraint(fields=['suscripcion', 'mes_facturado'], condition=Q(tipo='RECURRENTE'),
                                    name='recurrente_mes_unico'),
        ]

    def __str__(self):
        return self.numero_completo

    # ------------------------------------------------------------------ patrón State
    @property
    def estado_actual(self):
        """Objeto estado (IEstadoFactura) en el que la factura delega su comportamiento."""
        return ESTADOS[self.estado]

    def obtener_estado(self):
        return self.estado_actual.obtener_estado()

    # Lo que admite el estado actual, para las pantallas (sin efectos: solo consultan al estado).
    @property
    def editable(self):
        return self.estado_actual.editar(self)

    @property
    def admite_cobros(self):
        return self.estado_actual.puede_pasar_a(self.Estado.PAGADA)

    @property
    def rectificable(self):
        return self.estado_actual.puede_pasar_a(self.Estado.RECTIFICADA)

    @property
    def anulable(self):
        return self.estado_actual.puede_pasar_a(self.Estado.ANULADA)

    def cambiar_estado(self, nuevo, usuario=None, causa=''):
        """Lo usan los estados (y el flujo de aprobación) para pasar a otro estado. Comprueba que el
        estado actual admita la transición y avisa a los observadores. Cada cambio de estado tiene
        una causa registrada (FR21)."""
        from .estados import TransicionNoPermitida
        if nuevo == self.estado:
            return
        if not self.estado_actual.puede_pasar_a(nuevo):
            raise TransicionNoPermitida(
                f'Una factura {self.get_estado_display().lower()} no puede pasar a {self.Estado(nuevo).label.lower()}.')
        self.estado_anterior, self.causa_cambio, self.usuario_cambio = self.estado, causa, usuario
        self.estado = nuevo
        self.save(update_fields=['estado'])
        self.notificar_observadores()

    def crear_rectificativa(self, motivo, usuario=None):
        """Crea en borrador la rectificativa vinculada a esta factura, copiando sus líneas (CU-21,
        FR29). Los cambios se indican después sobre el borrador."""
        from .estados import exigir
        from .fabricas import FabricaFacturaRectificativa
        exigir(self.rectificable, 'rectificar', self)
        return FabricaFacturaRectificativa(self, motivo, usuario).crear_factura(self.cliente)

    # ------------------------------------------------------------------ patrón Observer
    _observadores = []

    @classmethod
    def suscribir_observador(cls, observador):
        """Los observadores se suscriben al arrancar la aplicación (facturacion/apps.py)."""
        if observador not in cls._observadores:
            cls._observadores.append(observador)

    def notificar_observadores(self):
        """Avisa a cada observador del último cambio de estado (estado_anterior → estado)."""
        for observador in self._observadores:
            observador.al_cambiar_estado(self)

    # ------------------------------------------------------------------ datos derivados
    @property
    def numero_completo(self):
        if self.numero:
            return f'{self.serie}-{self.numero:04d}'
        return 'Borrador'

    @property
    def emitida(self):
        return self.estado in self.ESTADOS_EMITIDOS or self.estado == self.Estado.ANULADA

    def recalcular_totales(self):
        t = self.totales()
        self.base_imponible, self.total_impuestos, self.importe_total = t['base'], t['impuestos'], t['total']

    @property
    def cobrado(self):
        if not hasattr(self, '_cobrado'):
            self._cobrado = self.cobros.aggregate(t=Sum('importe'))['t'] or CERO
        return self._cobrado

    @property
    def pendiente(self):
        if self.estado not in self.ESTADOS_PENDIENTES:
            return CERO
        return self.importe_total - self.cobrado

    @property
    def diferencia_pendiente(self):
        """Cobro asociado que no cuadra con el importe (FR43.2)."""
        return self.estado in self.ESTADOS_PENDIENTES and self.cobrado != CERO and self.cobrado != self.importe_total

    @property
    def disputa_abierta(self):
        return self.incidencias.filter(es_disputa=True, fecha_cierre__isnull=True).first()

    @property
    def recordatorios_pausados(self):
        return self.incidencias.filter(fecha_cierre__isnull=True).filter(Q(es_disputa=True) | Q(pausa_recordatorios=True)).exists()

    @property
    def estado_visible(self):
        """Texto del estado tal y como se ve en la interfaz."""
        if self.estado in self.ESTADOS_PENDIENTES and self.disputa_abierta:
            return 'En disputa'
        if self.estado == self.Estado.EMITIDA:
            if self.tipo == self.Tipo.RECTIFICATIVA:
                return 'Emitida'
            return 'Diferencia pendiente' if self.diferencia_pendiente else 'Pendiente'
        return self.get_estado_display()

    @property
    def dias_vencida(self):
        if self.estado == self.Estado.VENCIDA and self.fecha_vencimiento:
            return (hoy() - self.fecha_vencimiento).days
        return 0


class LineaFactura(models.Model):
    factura = models.ForeignKey(Factura, on_delete=models.CASCADE, null=True, blank=True, related_name='lineas')
    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.CASCADE, null=True, blank=True, related_name='lineas')
    producto = models.ForeignKey(ProductoCatalogo, on_delete=models.SET_NULL, null=True, blank=True)
    concepto = models.CharField(max_length=200)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=2)
    porcentaje_descuento = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    porcentaje_impuesto = models.DecimalField(max_digits=5, decimal_places=2, default=21)
    orden = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['orden', 'id']
        constraints = [models.CheckConstraint(
            condition=(Q(factura__isnull=False, presupuesto__isnull=True) | Q(factura__isnull=True, presupuesto__isnull=False)),
            name='linea_de_factura_o_presupuesto')]

    def __str__(self):
        return self.concepto

    @property
    def importes(self):
        return calcular_linea(self.cantidad, self.precio_unitario, self.porcentaje_descuento, self.porcentaje_impuesto)

    @property
    def base(self):
        return self.importes[0]

    @property
    def total(self):
        return self.importes[2]


class Envio(models.Model):
    class Tipo(models.TextChoices):
        FACTURA = 'FACTURA', 'Envío de factura'
        RECORDATORIO = 'RECORDATORIO', 'Recordatorio'
        PRESUPUESTO = 'PRESUPUESTO', 'Envío de presupuesto'

    class Estado(models.TextChoices):
        EN_COLA = 'EN_COLA', 'En cola'
        ENVIADO = 'ENVIADO', 'Enviado'
        ENTREGADO = 'ENTREGADO', 'Entregado'
        FALLIDO = 'FALLIDO', 'Fallido'
        REINTENTADO = 'REINTENTADO', 'Reintentado'

    factura = models.ForeignKey(Factura, on_delete=models.PROTECT, null=True, blank=True, related_name='envios')
    presupuesto = models.ForeignKey(Presupuesto, on_delete=models.PROTECT, null=True, blank=True, related_name='envios')
    plantilla = models.ForeignKey('configuracion.PlantillaMensaje', on_delete=models.PROTECT, null=True, blank=True)
    envio_original = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='reintentos')
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    canal = models.CharField(max_length=10, choices=[('EMAIL', 'Email'), ('WHATSAPP', 'WhatsApp')])
    destinatario = models.CharField(max_length=200)
    etiqueta = models.CharField(max_length=80, blank=True, help_text='p. ej. «Amistoso · día 3»')
    fecha_envio = models.DateTimeField(default=timezone.now)
    exitoso = models.BooleanField(default=False)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.EN_COLA)
    detalle_error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-fecha_envio']

    def __str__(self):
        return f'{self.get_tipo_display()} a {self.destinatario}'


class SolicitudAprobacion(models.Model):
    class Tipo(models.TextChoices):
        IMPORTE_MANUAL = 'IMPORTE_MANUAL', 'Importe manual'
        DESCUENTO_FACTURA = 'DESCUENTO_FACTURA', 'Descuento en factura'
        EXCEPCION_COMERCIAL = 'EXCEPCION_COMERCIAL', 'Excepción comercial'
        VENCIMIENTO_ESPECIAL = 'VENCIMIENTO_ESPECIAL', 'Vencimiento especial'
        FACTURA_IMPORTE_ALTO = 'FACTURA_IMPORTE_ALTO', 'Factura de importe alto'
        CAMBIO_RANGO = 'CAMBIO_RANGO', 'Cambio de rango'
        RECTIFICATIVA = 'RECTIFICATIVA', 'Rectificativa'
        INCOBRABLE = 'INCOBRABLE', 'Incobrable'
        ANULACION = 'ANULACION', 'Anulación'
        REGULARIZACION = 'REGULARIZACION', 'Regularización'

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'

    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='solicitudes')
    aprobador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='aprobaciones')
    asignado = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='aprobaciones_asignadas')
    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, null=True, blank=True, related_name='solicitudes')
    factura = models.ForeignKey(Factura, on_delete=models.PROTECT, null=True, blank=True, related_name='solicitudes')
    suscripcion = models.ForeignKey('clientes.Suscripcion', on_delete=models.PROTECT, null=True, blank=True, related_name='solicitudes')
    excepcion = models.OneToOneField('clientes.ExcepcionComercial', on_delete=models.PROTECT, null=True, blank=True, related_name='solicitud')
    revision = models.OneToOneField('clientes.RevisionRango', on_delete=models.PROTECT, null=True, blank=True, related_name='solicitud')
    tipo = models.CharField(max_length=22, choices=Tipo.choices)
    importe = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    valor_texto = models.CharField(max_length=60, blank=True, help_text='Valor que se muestra en la bandeja: «−20 %», «B → C»…')
    motivo = models.CharField(max_length=500)
    datos = models.JSONField(default=dict, blank=True)
    requiere_superadmin = models.BooleanField(default=False)
    nota_reasignacion = models.CharField(max_length=255, blank=True)
    comentario_resolucion = models.CharField(max_length=500, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE, db_index=True)
    fecha_solicitud = models.DateTimeField(default=timezone.now)
    fecha_resolucion = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-fecha_solicitud']

    def __str__(self):
        return f'APR-{self.pk:04d} {self.get_tipo_display()}'

    @property
    def codigo(self):
        return f'APR-{self.pk:04d}'

    @property
    def titulo(self):
        cliente = self.cliente.nombre if self.cliente else ''
        textos = {
            'EXCEPCION_COMERCIAL': f'{self.excepcion.descripcion if self.excepcion else "Excepción"} para {cliente}',
            'CAMBIO_RANGO': f'Cambio de rango {self.valor_texto} para {cliente}',
            'FACTURA_IMPORTE_ALTO': f'Factura de importe alto para {cliente}',
            'RECTIFICATIVA': f'Rectificativa de {self.datos.get("original", "")} para {cliente}',
            'INCOBRABLE': f'Declarar incobrable {self.factura.numero_completo if self.factura else ""}',
            'ANULACION': f'Anular {self.factura.numero_completo if self.factura else ""}',
            'VENCIMIENTO_ESPECIAL': f'Vencimiento el día {self.valor_texto} para {cliente}',
            'DESCUENTO_FACTURA': f'Descuento en factura para {cliente}',
            'IMPORTE_MANUAL': f'Importe modificado a mano para {cliente}',
            'REGULARIZACION': f'Regularización para {cliente}',
        }
        return textos.get(self.tipo, self.get_tipo_display())
