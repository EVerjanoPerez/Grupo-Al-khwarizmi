"""Bloque 1 · Usuarios, accesos y trabajo diario (USUARIO, DELEGACION_TEMPORAL, NOTIFICACION,
ALERTA_CORPORATIVA, COMENTARIO, DOCUMENTO_ADJUNTO)."""
import os

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.urls import reverse
from django.utils import timezone

CANALES = [('INTERNO', 'En la app'), ('EMAIL', 'Email'), ('WHATSAPP', 'WhatsApp')]

# Tipos de aviso que el usuario puede configurar en «Mi cuenta y avisos» (FR46.2)
CATEGORIAS_AVISO = [
    ('VENCIMIENTO', 'Vencimientos de mis clientes'),
    ('PAGO', 'Pagos recibidos'),
    ('ENVIO', 'Problemas de envío'),
    ('APROBACION', 'Aprobaciones'),
    ('MENCION', 'Menciones en comentarios'),
    ('ASIGNACION', 'Asignaciones y delegaciones'),
    ('SISTEMA', 'Avisos del sistema'),
]
PREFERENCIAS_DEFECTO = {
    'VENCIMIENTO': ['INTERNO', 'EMAIL'], 'PAGO': ['INTERNO'], 'ENVIO': ['INTERNO', 'EMAIL'],
    'APROBACION': ['INTERNO', 'EMAIL'], 'MENCION': ['INTERNO', 'EMAIL'], 'ASIGNACION': ['INTERNO'],
    'SISTEMA': ['INTERNO'],
}


def preferencias_defecto():
    return {k: list(v) for k, v in PREFERENCIAS_DEFECTO.items()}


class GestorUsuarios(BaseUserManager):
    def create_user(self, correo_corporativo, nombre, password=None, rol='USUARIO', **extra):
        if not correo_corporativo:
            raise ValueError('El correo corporativo es obligatorio.')
        usuario = self.model(correo_corporativo=self.normalize_email(correo_corporativo).lower(), nombre=nombre,
                             rol=rol, **extra)
        if password:
            usuario.set_password(password)
        else:
            usuario.set_unusable_password()
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, correo_corporativo, nombre, password=None, **extra):
        extra.setdefault('puede_gestionar_usuarios', True)
        return self.create_user(correo_corporativo, nombre, password, rol='SUPERADMIN', **extra)


class Usuario(AbstractBaseUser):
    class Rol(models.TextChoices):
        USUARIO = 'USUARIO', 'Usuario'
        ADMIN = 'ADMIN', 'Administrador'
        SUPERADMIN = 'SUPERADMIN', 'Superadministrador'

    nombre = models.CharField(max_length=120)
    correo_corporativo = models.EmailField(unique=True)
    rol = models.CharField(max_length=12, choices=Rol.choices, default=Rol.USUARIO)
    puede_gestionar_usuarios = models.BooleanField(default=False)
    activo = models.BooleanField(default=True)
    invitacion_pendiente = models.BooleanField(default=False)
    intentos_fallidos = models.PositiveIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    idioma = models.CharField(max_length=2, choices=[('es', 'Español'), ('en', 'Inglés')], default='es')
    preferencias_avisos = models.JSONField(default=preferencias_defecto)
    fecha_alta = models.DateTimeField(default=timezone.now)
    fecha_invitacion = models.DateTimeField(null=True, blank=True)
    motivo_desactivacion = models.CharField(max_length=255, blank=True)

    objects = GestorUsuarios()
    USERNAME_FIELD = 'correo_corporativo'
    EMAIL_FIELD = 'correo_corporativo'
    REQUIRED_FIELDS = ['nombre']

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    @property
    def is_active(self):
        return self.activo

    @property
    def es_admin(self):
        return self.rol in (self.Rol.ADMIN, self.Rol.SUPERADMIN)

    @property
    def es_superadmin(self):
        return self.rol == self.Rol.SUPERADMIN

    @property
    def iniciales(self):
        partes = [p for p in self.nombre.split() if p[:1].isalpha()]
        return ''.join(p[0] for p in partes[:2]).upper() or '?'

    @property
    def nombre_corto(self):
        return self.nombre.split()[0] if self.nombre else ''

    @property
    def rol_texto(self):
        """Rol en femenino o masculino según lo indique el propio usuario no es posible: se usa el
        nombre neutro del rol."""
        return self.get_rol_display()

    @property
    def esta_bloqueado(self):
        return bool(self.bloqueado_hasta and self.bloqueado_hasta > timezone.now())

    def canales_para(self, categoria):
        return (self.preferencias_avisos or {}).get(categoria, PREFERENCIAS_DEFECTO.get(categoria, ['INTERNO']))


class DelegacionTemporal(models.Model):
    titular = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='delegaciones_dadas')
    sustituto = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='delegaciones_recibidas')
    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    clientes = models.ManyToManyField('clientes.Cliente', related_name='delegaciones', db_table='usuarios_delegacion_cliente')
    creada_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='+', null=True)
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_inicio']

    def __str__(self):
        return f'{self.titular} → {self.sustituto}'

    def activa_en(self, fecha):
        return self.fecha_inicio <= fecha <= self.fecha_fin


class Notificacion(models.Model):
    class Prioridad(models.TextChoices):
        BAJA = 'BAJA', 'Baja'
        MEDIA = 'MEDIA', 'Media'
        ALTA = 'ALTA', 'Alta'

    class Estado(models.TextChoices):
        NO_LEIDA = 'NO_LEIDA', 'Sin leer'
        LEIDA = 'LEIDA', 'Leída'
        ATENDIDA = 'ATENDIDA', 'Atendida'

    TIPOS_ELEMENTO = [('CLIENTE', 'Cliente'), ('FACTURA', 'Factura'), ('COBRO', 'Cobro'), ('INCIDENCIA', 'Incidencia'),
                      ('SOLICITUD_APROBACION', 'Aprobación'), ('REVISION_RANGO', 'Revisión de rango'),
                      ('SUSCRIPCION', 'Suscripción'), ('PRESUPUESTO', 'Presupuesto'), ('INFORME', 'Informe'),
                      ('PROCESO', 'Proceso')]

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name='notificaciones')
    mensaje = models.CharField(max_length=255)
    detalle = models.CharField(max_length=255, blank=True)
    categoria = models.CharField(max_length=12, choices=CATEGORIAS_AVISO, default='SISTEMA')
    canal = models.CharField(max_length=10, choices=CANALES, default='INTERNO')
    prioridad = models.CharField(max_length=5, choices=Prioridad.choices, default=Prioridad.MEDIA)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.NO_LEIDA)
    tipo_elemento = models.CharField(max_length=24, choices=TIPOS_ELEMENTO, blank=True)
    id_elemento = models.PositiveBigIntegerField(null=True, blank=True)
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_creacion']
        constraints = [models.CheckConstraint(
            condition=(models.Q(tipo_elemento='', id_elemento__isnull=True) | (~models.Q(tipo_elemento='') & models.Q(id_elemento__isnull=False))),
            name='notificacion_elemento_completo')]

    def __str__(self):
        return self.mensaje

    @property
    def url(self):
        rutas = {'CLIENTE': 'clientes:ficha', 'FACTURA': 'facturacion:detalle', 'INCIDENCIA': 'cobros:incidencia',
                 'SOLICITUD_APROBACION': 'facturacion:aprobaciones', 'REVISION_RANGO': 'clientes:revision',
                 'PRESUPUESTO': 'facturacion:presupuesto', 'INFORME': 'informes:panel', 'PROCESO': 'configuracion:procesos',
                 'COBRO': 'cobros:conciliar', 'SUSCRIPCION': 'clientes:ficha'}
        if not self.tipo_elemento:
            return reverse('usuarios:notificaciones')
        if self.tipo_elemento == 'SOLICITUD_APROBACION':
            return reverse('facturacion:aprobaciones') + f'?id={self.id_elemento}'
        if self.tipo_elemento == 'REVISION_RANGO':
            return reverse('clientes:revision')
        if self.tipo_elemento in ('INFORME', 'PROCESO'):
            return reverse(rutas[self.tipo_elemento])
        if self.tipo_elemento == 'SUSCRIPCION':
            from clientes.models import Suscripcion
            s = Suscripcion.objects.filter(pk=self.id_elemento).first()
            return reverse('clientes:ficha', args=[s.cliente_id]) if s else reverse('clientes:lista')
        return reverse(rutas[self.tipo_elemento], args=[self.id_elemento])


class AlertaCorporativa(models.Model):
    class Condicion(models.TextChoices):
        FACTURA_VENCIDA_DIAS = 'FACTURA_VENCIDA_DIAS', 'Una factura lleva vencida más de N días'
        DEUDA_CLIENTE_SUPERIOR = 'DEUDA_CLIENTE_SUPERIOR', 'Un cliente debe más de N €'
        FALLOS_ENVIO = 'FALLOS_ENVIO', 'Un cliente acumula N fallos de envío'
        REVISION_SIN_RESOLVER_DIAS = 'REVISION_SIN_RESOLVER_DIAS', 'Una revisión anual lleva N días sin resolver'
        COBRO_SIN_CONCILIAR_DIAS = 'COBRO_SIN_CONCILIAR_DIAS', 'Un cobro lleva N días sin conciliar'
        PROCESO_FALLIDO = 'PROCESO_FALLIDO', 'Falla un proceso automático'

    nombre = models.CharField(max_length=120)
    condicion = models.CharField(max_length=30, choices=Condicion.choices)
    valor_umbral = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    canales = models.JSONField(default=list)
    destinatarios = models.ManyToManyField(Usuario, related_name='alertas', db_table='usuarios_alerta_destinatario')
    activa = models.BooleanField(default=True)
    creada_por = models.ForeignKey(Usuario, on_delete=models.SET_NULL, null=True, related_name='+')

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


def ruta_adjunto(instancia, nombre):
    ahora = timezone.now()
    return f'adjuntos/{ahora:%Y/%m}/{ahora:%d%H%M%S%f}_{os.path.basename(nombre)}'


class Comentario(models.Model):
    autor = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='comentarios')
    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, null=True, blank=True, related_name='comentarios')
    factura = models.ForeignKey('facturacion.Factura', on_delete=models.PROTECT, null=True, blank=True, related_name='comentarios')
    incidencia = models.ForeignKey('cobros.Incidencia', on_delete=models.PROTECT, null=True, blank=True, related_name='comentarios')
    texto = models.TextField()
    restringido_solo_admin = models.BooleanField(default=False)
    fecha_creacion = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_creacion']

    def __str__(self):
        return self.texto[:40]


class DocumentoAdjunto(models.Model):
    TIPOS = [('PEDIDO', 'Pedido'), ('PRESUPUESTO_ACEPTADO', 'Presupuesto aceptado'), ('JUSTIFICANTE', 'Justificante'),
             ('DOCUMENTO_FIRMADO', 'Documento firmado'), ('DOCUMENTO_GESTORIA', 'Documento de gestoría'), ('OTRO', 'Otro')]
    FORMATOS = [('PDF', 'PDF'), ('CSV', 'CSV'), ('PNG', 'PNG'), ('JPG', 'JPG'), ('ZIP', 'ZIP')]

    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name='adjuntos')
    cliente = models.ForeignKey('clientes.Cliente', on_delete=models.PROTECT, null=True, blank=True, related_name='adjuntos')
    factura = models.ForeignKey('facturacion.Factura', on_delete=models.PROTECT, null=True, blank=True, related_name='adjuntos')
    incidencia = models.ForeignKey('cobros.Incidencia', on_delete=models.PROTECT, null=True, blank=True, related_name='adjuntos')
    nombre_archivo = models.CharField(max_length=200)
    archivo = models.FileField(upload_to=ruta_adjunto, db_column='ruta_archivo')
    formato = models.CharField(max_length=3, choices=FORMATOS)
    tipo = models.CharField(max_length=24, choices=TIPOS, default='OTRO')
    descripcion = models.CharField(max_length=200, blank=True)
    tamano_bytes = models.BigIntegerField(default=0)
    fecha_subida = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha_subida']

    def __str__(self):
        return self.nombre_archivo
