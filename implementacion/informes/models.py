"""Bloque 6 · Informes, paquetes y operaciones masivas (INFORME)."""
from django.conf import settings
from django.db import models
from django.utils import timezone


def ruta_informe(instancia, nombre):
    return f'informes/{timezone.now():%Y/%m}/{nombre}'


class Informe(models.Model):
    class Tipo(models.TextChoices):
        LISTADO = 'LISTADO', 'Listado'
        PAQUETE_GESTORIA = 'PAQUETE_GESTORIA', 'Paquete para la gestoría'

    class Formato(models.TextChoices):
        CSV = 'CSV', 'CSV'
        PDF = 'PDF', 'PDF'
        ZIP = 'ZIP', 'ZIP'

    class Estado(models.TextChoices):
        EN_PROCESO = 'EN_PROCESO', 'Generando'
        LISTO = 'LISTO', 'Listo'
        ERROR = 'ERROR', 'Error'

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='informes')
    periodo = models.ForeignKey('configuracion.PeriodoContable', on_delete=models.PROTECT, null=True, blank=True, related_name='informes')
    tipo = models.CharField(max_length=18, choices=Tipo.choices, default=Tipo.LISTADO)
    nombre = models.CharField(max_length=120)
    formato = models.CharField(max_length=3, choices=Formato.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.EN_PROCESO)
    filtros = models.JSONField(default=dict, blank=True)
    archivo = models.FileField(upload_to=ruta_informe, blank=True, db_column='ruta_archivo')
    tamano_bytes = models.BigIntegerField(default=0)
    version = models.PositiveIntegerField(default=1)
    detalle_error = models.CharField(max_length=255, blank=True)
    fecha_generacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_generacion']

    def __str__(self):
        return self.nombre
