"""Bloque 2 · Configuración, auditoría y datos (CONFIGURACION_SISTEMA, PLANTILLA_MENSAJE, FESTIVO,
TARIFA_RANGO, PERIODO_CONTABLE, REGISTRO_AUDITORIA, CONEXION_PASARELA, EJECUCION_PROCESO, COPIA_SEGURIDAD)."""
from datetime import time
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import models
from django.utils import timezone

from nucleo.fechas import hoy


class ConfiguracionSistema(models.Model):
    """Patrón Singleton: una sola fila (pk=1) con la configuración global. Se obtiene siempre con
    ConfiguracionSistema.obtener_instancia(); no se puede crear otra ni borrarla."""

    plazo_pago_defecto = models.PositiveIntegerField('Plazo de pago (días)', default=5)
    dia_primer_recordatorio = models.PositiveIntegerField('Primer recordatorio (día)', default=3)
    dia_segundo_recordatorio = models.PositiveIntegerField('Segundo recordatorio (día)', default=5)
    dias_entre_recordatorios = models.PositiveIntegerField('Después del vencimiento, cada (días)', default=3)
    hora_envios = models.TimeField('Hora de los envíos', default=time(9, 0))
    recordatorios_whatsapp = models.BooleanField('Usar WhatsApp si el contacto consiente', default=True)
    impuesto_defecto = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('21.00'))
    moneda_base = models.CharField(max_length=3, default='EUR')
    umbral_aprobacion_inferior = models.DecimalField('Necesita administrador desde', max_digits=12, decimal_places=2, default=Decimal('1000.00'))
    umbral_aprobacion_superior = models.DecimalField('Necesita superadministrador desde', max_digits=12, decimal_places=2, default=Decimal('5000.00'))
    descuento_maximo_sin_aprobacion = models.DecimalField('Descuento máximo sin aprobación (%)', max_digits=5, decimal_places=2, default=Decimal('15.00'))
    umbral_importe_anomalo = models.DecimalField('Avisar de importes anómalos desde', max_digits=12, decimal_places=2, default=Decimal('10000.00'))
    deteccion_anomalias = models.BooleanField('Detección de importes anómalos', default=True)
    serie_ordinaria = models.CharField(max_length=5, default='F')
    serie_rectificativa = models.CharField(max_length=5, default='R')
    serie_presupuesto = models.CharField(max_length=5, default='P')
    periodicidad_copias = models.PositiveIntegerField('Copia de seguridad cada (días)', default=1)
    copias_conservar_dias = models.PositiveIntegerField('Conservar copias (días)', default=30)
    informes_conservar_dias = models.PositiveIntegerField('Conservar informes generados (días)', default=90)
    dominio_correo = models.CharField('Dominio de correo permitido', max_length=80, default='turbineh.com')
    mes_revision_anual = models.PositiveIntegerField('Mes de la revisión anual', default=12)
    # Datos del emisor y de soporte (FR55.1, FR37)
    emisor_razon_social = models.CharField(max_length=150, default='TurbineH S.L.')
    emisor_nif = models.CharField(max_length=20, default='B00000000')
    emisor_direccion = models.CharField(max_length=200, default='C/ Ejemplo 1')
    emisor_ciudad = models.CharField(max_length=80, default='Madrid')
    emisor_codigo_postal = models.CharField(max_length=10, default='28001')
    emisor_pais = models.CharField(max_length=60, default='España')
    emisor_iban = models.CharField(max_length=40, default='ES00 0000 0000 0000 0000 0000')
    emisor_email = models.EmailField(default='facturacion@turbineh.com')
    soporte_email = models.EmailField(default='soporte@turbineh.com')
    soporte_telefono = models.CharField(max_length=30, default='900 000 000')
    soporte_horario = models.CharField(max_length=80, default='L-V de 9:00 a 18:00')
    logo = models.FileField(upload_to='emisor/', blank=True)

    class Meta:
        verbose_name = 'configuración del sistema'

    def __str__(self):
        return 'Configuración del sistema'

    @classmethod
    def obtener_instancia(cls):
        instancia, _ = cls.objects.get_or_create(pk=1)
        return instancia

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied('La configuración del sistema no se puede borrar.')

    def serie(self, tipo, anio=None):
        anio = anio or hoy().year
        prefijo = {'RECTIFICATIVA': self.serie_rectificativa, 'PRESUPUESTO': self.serie_presupuesto}.get(tipo, self.serie_ordinaria)
        return f'{prefijo}-{anio}'


class Impuesto(models.Model):
    nombre = models.CharField(max_length=60)
    porcentaje = models.DecimalField(max_digits=5, decimal_places=2)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['-porcentaje']

    def __str__(self):
        from nucleo.dinero import porcentaje
        return f'{self.nombre} ({porcentaje(self.porcentaje)} %)'


class Moneda(models.Model):
    codigo = models.CharField(max_length=3, unique=True)
    nombre = models.CharField(max_length=40)
    tipo_cambio = models.DecimalField('Equivale en moneda base', max_digits=12, decimal_places=6, default=Decimal('1'))
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ['codigo']

    def __str__(self):
        return self.codigo


class PlantillaMensaje(models.Model):
    class TipoEvento(models.TextChoices):
        EMISION_FACTURA = 'EMISION_FACTURA', 'Factura emitida'
        RECORDATORIO_PREVIO = 'RECORDATORIO_PREVIO', 'Recordatorio amistoso'
        RECORDATORIO_IMPAGO = 'RECORDATORIO_IMPAGO', 'Recordatorio tras vencer'
        ENVIO_PRESUPUESTO = 'ENVIO_PRESUPUESTO', 'Presupuesto'
        DISPUTA_RESUELTA = 'DISPUTA_RESUELTA', 'Disputa resuelta'
        INVITACION_USUARIO = 'INVITACION_USUARIO', 'Invitación de usuario'
        RECUPERACION_PASSWORD = 'RECUPERACION_PASSWORD', 'Recuperar contraseña'

    tipo_evento = models.CharField(max_length=24, choices=TipoEvento.choices)
    idioma = models.CharField(max_length=2, choices=[('es', 'Español'), ('en', 'Inglés')], default='es')
    canal = models.CharField(max_length=10, choices=[('EMAIL', 'Email'), ('WHATSAPP', 'WhatsApp')], default='EMAIL')
    asunto = models.CharField(max_length=200, blank=True)
    cuerpo = models.TextField()
    version = models.PositiveIntegerField(default=1)
    fecha_modificacion = models.DateTimeField(default=timezone.now)
    modificada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['tipo_evento', 'idioma', 'canal']
        constraints = [models.UniqueConstraint(fields=['tipo_evento', 'idioma', 'canal'], name='plantilla_unica')]

    def __str__(self):
        return f'{self.get_tipo_evento_display()} · {self.idioma} · {self.canal}'


class Festivo(models.Model):
    fecha = models.DateField(primary_key=True)
    descripcion = models.CharField(max_length=80)

    class Meta:
        ordering = ['fecha']

    def __str__(self):
        return f'{self.fecha:%d/%m/%Y} {self.descripcion}'


class TarifaRango(models.Model):
    nombre = models.CharField(max_length=10, unique=True)
    facturacion_minima = models.DecimalField(max_digits=14, decimal_places=2)
    facturacion_maxima = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    cuota_mensual = models.DecimalField(max_digits=10, decimal_places=2)
    fecha_efecto = models.DateField(default=hoy)

    class Meta:
        ordering = ['facturacion_minima']

    def __str__(self):
        return self.nombre

    @property
    def descripcion(self):
        from nucleo.dinero import formato_importe
        if self.facturacion_maxima is None:
            return f'Más de {formato_importe(self.facturacion_minima, decimales=0)}'
        if not self.facturacion_minima:
            return f'Hasta {formato_importe(self.facturacion_maxima, decimales=0)}'
        return f'De {formato_importe(self.facturacion_minima, decimales=0)} a {formato_importe(self.facturacion_maxima, decimales=0)}'

    @classmethod
    def para_facturacion(cls, importe):
        for t in cls.objects.all():
            if importe >= t.facturacion_minima and (t.facturacion_maxima is None or importe < t.facturacion_maxima):
                return t
        return cls.objects.last()


class PeriodoContable(models.Model):
    id_periodo = models.CharField(max_length=10, primary_key=True)   # '2026-11' o '2026-T3'
    tipo = models.CharField(max_length=10, choices=[('MENSUAL', 'Mensual'), ('TRIMESTRAL', 'Trimestral')])
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    cerrado = models.BooleanField(default=False)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    cerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    motivo_reapertura = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-fecha_inicio', 'tipo']

    def __str__(self):
        return self.nombre

    @property
    def nombre(self):
        from nucleo.fechas import nombre_mes
        if self.tipo == 'TRIMESTRAL':
            return f'{self.id_periodo[-1]}T {self.fecha_inicio.year}'
        return nombre_mes(self.fecha_inicio).capitalize()

    @classmethod
    def fecha_cerrada(cls, fecha):
        return cls.objects.filter(cerrado=True, fecha_inicio__lte=fecha, fecha_fin__gte=fecha).exists()


class RegistroAuditoria(models.Model):
    """Auditoría de negocio: solo se puede insertar y consultar (FR59). Nadie la edita ni la borra."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    fecha_hora = models.DateTimeField(default=timezone.now, db_index=True)
    tipo_operacion = models.CharField(max_length=60, db_index=True)
    entidad_afectada = models.CharField(max_length=160)
    valor_anterior = models.TextField(blank=True)
    valor_nuevo = models.TextField(blank=True)

    class Meta:
        ordering = ['-fecha_hora', '-id']

    def __str__(self):
        return f'{self.fecha_hora:%d/%m/%Y %H:%M} {self.tipo_operacion}'

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionDenied('La auditoría no se puede modificar.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied('La auditoría no se puede borrar.')

    # Patrón Observer (Bloque 4): la auditoría observa los cambios de estado de las facturas.
    # Observa como clase: cada aviso crea un registro nuevo y nunca modifica uno existente.
    @staticmethod
    def al_cambiar_estado(factura):
        anterior, nuevo = factura.Estado(factura.estado_anterior).label, factura.Estado(factura.estado).label
        causa = factura.causa_cambio
        RegistroAuditoria.objects.create(
            usuario=factura.usuario_cambio, tipo_operacion='Cambio de estado de factura',
            entidad_afectada=f'Factura {factura.numero_completo}',
            valor_anterior=anterior, valor_nuevo=f'{nuevo}{" · " + causa if causa and causa != nuevo else ""}')


class ConexionPasarela(models.Model):
    proveedor = models.CharField(max_length=10, choices=[('STRIPE', 'Stripe'), ('REVOLUT', 'Revolut')], unique=True)
    entorno = models.CharField(max_length=10, choices=[('SANDBOX', 'Pruebas (simulado)'), ('PRODUCCION', 'Producción')], default='SANDBOX')
    clave_publicable = models.CharField(max_length=120, blank=True)
    api_key_cifrada = models.TextField(blank=True)
    webhook_secret_cifrado = models.TextField(blank=True)
    cuenta = models.CharField(max_length=80, blank=True)
    activa = models.BooleanField(default=False)
    ultima_consulta = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.get_proveedor_display()

    def guardar_credenciales_cifradas(self, api_key, secret):
        """Guarda la clave y el secreto del webhook cifrados (CU-04, NFR17). Un valor vacío deja el
        que ya estaba guardado."""
        from nucleo.cifrado import cifrar
        if api_key and api_key.strip():
            self.api_key_cifrada = cifrar(api_key.strip())
        if secret and secret.strip():
            self.webhook_secret_cifrado = cifrar(secret.strip())
        self.save()
        return True

    def probar_conexion(self):
        """Comprueba las credenciales guardadas (CU-04, paso 3). Devuelve si son correctas; el motivo
        queda en `mensaje_prueba` para mostrarlo en pantalla."""
        from nucleo.cifrado import descifrar
        if not self.api_key_cifrada:
            self.mensaje_prueba = 'Falta la clave secreta.' if self.proveedor == 'STRIPE' else 'Falta el token de acceso.'
            return False
        clave = descifrar(self.api_key_cifrada)
        if self.proveedor == 'STRIPE' and not clave.startswith(('sk_test_', 'sk_live_')):
            self.mensaje_prueba = 'La clave secreta de Stripe debe empezar por sk_test_ o sk_live_.'
            return False
        if self.proveedor == 'REVOLUT' and len(clave) < 12:
            self.mensaje_prueba = 'El token de acceso de Revolut no es válido.'
            return False
        simulado = 'entorno de pruebas simulado' if self.proveedor == 'STRIPE' else 'simulado'
        self.mensaje_prueba = f'Conexión correcta con {self.get_proveedor_display()} ({simulado}).'
        return True

    def obtener_cliente_api(self):
        """Cliente de la API del proveedor: su adaptador IPasarela, que usa las credenciales de esta
        conexión (CU-04, CU-11)."""
        from cobros.pasarelas import obtener_pasarela
        return obtener_pasarela(self.proveedor, self)


class EjecucionProceso(models.Model):
    class Tipo(models.TextChoices):
        GENERACION_MENSUAL = 'GENERACION_MENSUAL', 'Generación mensual'
        RECORDATORIOS_IMPAGO = 'RECORDATORIOS_IMPAGO', 'Recordatorios'
        CONSULTA_COBROS = 'CONSULTA_COBROS', 'Consulta de cobros'
        REVISION_ANUAL = 'REVISION_ANUAL', 'Revisión anual de rangos'
        COPIA_SEGURIDAD = 'COPIA_SEGURIDAD', 'Copia de seguridad'
        ACCIONES_PROGRAMADAS = 'ACCIONES_PROGRAMADAS', 'Tareas diarias'
        INFORME = 'INFORME', 'Generación de informes'

    class Estado(models.TextChoices):
        PROCESANDO = 'PROCESANDO', 'Procesando'
        COMPLETADA = 'COMPLETADA', 'Completada'
        COMPLETADA_CON_ERRORES = 'COMPLETADA_CON_ERRORES', 'Completada con errores'
        FALLIDA = 'FALLIDA', 'Fallida'

    tipo_proceso = models.CharField(max_length=24, choices=Tipo.choices)
    estado = models.CharField(max_length=24, choices=Estado.choices, default=Estado.PROCESANDO)
    clave = models.CharField(max_length=20, blank=True, help_text='Periodo procesado, p. ej. 2026-12')
    fecha_inicio = models.DateTimeField(default=timezone.now)
    fecha_fin = models.DateTimeField(null=True, blank=True)
    total_generadas = models.PositiveIntegerField(default=0)
    total_omitidas = models.PositiveIntegerField(default=0)
    total_errores = models.PositiveIntegerField(default=0)
    detalle_errores = models.TextField(blank=True)
    resumen = models.CharField(max_length=200, blank=True)
    lanzado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['-fecha_inicio']

    def __str__(self):
        return f'{self.get_tipo_proceso_display()} {self.fecha_inicio:%d/%m/%Y %H:%M}'

    def terminar(self, resumen=''):
        self.fecha_fin = timezone.now()
        self.estado = self.Estado.COMPLETADA_CON_ERRORES if self.total_errores else self.Estado.COMPLETADA
        self.resumen = resumen[:200]
        self.save()


class CopiaSeguridad(models.Model):
    ejecucion = models.OneToOneField(EjecucionProceso, on_delete=models.PROTECT, null=True, blank=True)
    usuario_restaura = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_creacion = models.DateTimeField(default=timezone.now)
    ruta_archivo = models.CharField(max_length=255)
    tamano_bytes = models.BigIntegerField(default=0)
    verificada = models.BooleanField(default=False)
    fecha_restauracion = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'Copia {self.fecha_creacion:%d/%m/%Y %H:%M}'
