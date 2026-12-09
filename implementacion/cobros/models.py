"""Bloque 5 · Cobros, impagos e incidencias (COBRO, INCIDENCIA)."""
from django.conf import settings
from django.db import models
from django.utils import timezone


def ruta_justificante(instancia, nombre):
    return f'justificantes/{timezone.now():%Y/%m}/{timezone.now():%d%H%M%S}_{nombre}'


class Cobro(models.Model):
    class Origen(models.TextChoices):
        STRIPE = 'STRIPE', 'Stripe'
        REVOLUT = 'REVOLUT', 'Revolut'
        MANUAL = 'MANUAL', 'Manual'

    factura = models.ForeignKey('facturacion.Factura', on_delete=models.PROTECT, null=True, blank=True, related_name='cobros')
    referencia_externa = models.CharField(max_length=80, unique=True, null=True, blank=True)
    origen = models.CharField(max_length=8, choices=Origen.choices)
    fecha_cobro = models.DateField()
    importe = models.DecimalField(max_digits=12, decimal_places=2)
    moneda = models.CharField(max_length=3, default='EUR')
    concepto = models.CharField(max_length=200, blank=True)
    pagador = models.CharField(max_length=150, blank=True)
    medio = models.CharField(max_length=30, blank=True)
    justificante = models.FileField(upload_to=ruta_justificante, blank=True, db_column='ruta_justificante')
    sugerencia = models.CharField(max_length=200, blank=True, help_text='Por qué no se pudo conciliar solo')
    regla_conciliacion = models.CharField(max_length=80, blank=True)
    conciliado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    fecha_conciliacion = models.DateTimeField(null=True, blank=True)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    fecha_registro = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_cobro', '-id']

    def __str__(self):
        return f'Cobro {self.referencia_externa or self.pk}'

    @property
    def conciliado(self):
        return self.factura_id is not None


class Incidencia(models.Model):
    class Prioridad(models.TextChoices):
        BAJA = 'BAJA', 'Baja'
        MEDIA = 'MEDIA', 'Media'
        ALTA = 'ALTA', 'Alta'

    class Tipo(models.TextChoices):
        FACTURACION = 'FACTURACION', 'Facturación'
        ENTREGA = 'ENTREGA', 'Problema de entrega'
        DISPUTA = 'DISPUTA', 'Disputa'

    responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='incidencias')
    abierta_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, null=True, blank=True, related_name='incidencias')
    factura = models.ForeignKey('facturacion.Factura', on_delete=models.PROTECT, null=True, blank=True, related_name='incidencias')
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.FACTURACION)
    titulo = models.CharField(max_length=150)
    descripcion = models.TextField()
    prioridad = models.CharField(max_length=5, choices=Prioridad.choices, default=Prioridad.MEDIA)
    es_disputa = models.BooleanField(default=False)
    pausa_recordatorios = models.BooleanField(default=False)
    fecha_apertura = models.DateTimeField(default=timezone.now)
    fecha_revision = models.DateField(null=True, blank=True)
    resolucion = models.TextField(blank=True)
    fecha_cierre = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['fecha_cierre', '-fecha_apertura']

    def __str__(self):
        return self.titulo

    @property
    def abierta(self):
        return self.fecha_cierre is None

    @property
    def estado_visible(self):
        if not self.abierta:
            return 'Resuelta'
        return 'En disputa' if self.es_disputa else 'Abierta'
