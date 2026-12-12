"""Flujo de aprobación de operaciones sensibles (FR20, CU-27)."""
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from configuracion.servicios import auditar, config
from nucleo.dinero import formato_importe
from nucleo.fechas import hoy
from usuarios.models import Usuario
from usuarios.servicios import notificar

from .estados import exigir
from .models import Factura, SolicitudAprobacion

TIPOS_FACTURA = {'FACTURA_IMPORTE_ALTO', 'DESCUENTO_FACTURA', 'IMPORTE_MANUAL', 'RECTIFICATIVA'}


class AprobacionNoPermitida(Exception):
    pass


def crear_solicitud(tipo, solicitante, motivo, cliente=None, importe=None, valor_texto='', factura=None,
                    suscripcion=None, excepcion=None, revision=None, datos=None):
    cfg = config()
    requiere_super = importe is not None and abs(importe) >= cfg.umbral_aprobacion_superior
    s = SolicitudAprobacion.objects.create(
        tipo=tipo, solicitante=solicitante, motivo=motivo[:500], cliente=cliente, importe=importe, valor_texto=valor_texto,
        factura=factura, suscripcion=suscripcion, excepcion=excepcion, revision=revision, datos=datos or {},
        requiere_superadmin=requiere_super)
    roles = ['SUPERADMIN'] if requiere_super else ['ADMIN', 'SUPERADMIN']
    for u in Usuario.objects.filter(activo=True, rol__in=roles).exclude(pk=solicitante.pk):
        notificar(u, f'Nueva solicitud: {s.titulo}', categoria='APROBACION', detalle=f'{solicitante} · {valor_texto}',
                  elemento=('SOLICITUD_APROBACION', s.pk))
    auditar(solicitante, 'Solicitar aprobación', s.codigo, '', f'{s.get_tipo_display()} · {valor_texto}')
    return s


def visibles(usuario):
    """El administrador ve la bandeja global; el usuario, solo sus solicitudes (FR20.2)."""
    qs = SolicitudAprobacion.objects.select_related('cliente', 'solicitante', 'aprobador', 'asignado', 'factura')
    if usuario.es_admin:
        return qs
    return qs.filter(solicitante=usuario)


def pendientes_para(usuario):
    qs = visibles(usuario).filter(estado='PENDIENTE')
    if usuario.es_admin:
        return qs.filter(Q(asignado__isnull=True) | Q(asignado=usuario))
    return qs


def puede_aprobar(usuario, s):
    """Devuelve (True, '') o (False, motivo). El sistema explica por qué (FR20)."""
    if s.estado != SolicitudAprobacion.Estado.PENDIENTE:
        return False, 'Esta solicitud ya está resuelta.'
    if not usuario.es_admin:
        return False, 'Solo administración puede aprobar solicitudes.'
    if s.solicitante_id == usuario.pk:
        return False, 'No puedes aprobar tu propia solicitud (separación de funciones).'
    if s.requiere_superadmin and not usuario.es_superadmin:
        return False, (f'Supera {formato_importe(config().umbral_aprobacion_superior, decimales=0)}: '
                       'la aprueba un superadministrador.')
    if s.asignado_id and s.asignado_id != usuario.pk and not usuario.es_superadmin:
        return False, f'Está asignada a {s.asignado}.'
    return True, ''


@transaction.atomic
def resolver(s, usuario, aprobar, comentario=''):
    ok, motivo = puede_aprobar(usuario, s)
    if not ok:
        raise AprobacionNoPermitida(motivo)
    if not aprobar and not comentario.strip():
        raise AprobacionNoPermitida('Escribe un comentario para el solicitante al rechazar.')
    s.estado = SolicitudAprobacion.Estado.APROBADA if aprobar else SolicitudAprobacion.Estado.RECHAZADA
    s.aprobador = usuario
    s.comentario_resolucion = comentario.strip()[:500]
    s.fecha_resolucion = timezone.now()
    s.save()
    (_aplicar if aprobar else _deshacer)(s, usuario)
    texto = 'Aprobada' if aprobar else 'Rechazada'
    notificar(s.solicitante, f'{texto} tu solicitud: {s.titulo}', categoria='APROBACION',
              prioridad='MEDIA' if aprobar else 'ALTA', detalle=comentario[:200] or f'por {usuario}',
              elemento=('SOLICITUD_APROBACION', s.pk))
    auditar(usuario, f'{"Aprobar" if aprobar else "Rechazar"} solicitud', s.codigo, 'Pendiente', f'{texto} · {comentario}'.strip(' ·'))
    return s


def _aplicar(s, usuario):
    from clientes.servicios import aplicar_revision, emitir_prorrateo_pendiente
    from .servicios import avisar_responsable, emitir
    if s.tipo in TIPOS_FACTURA and s.factura:
        emitir(s.factura, usuario)
    elif s.tipo == 'INCOBRABLE' and s.factura:
        s.factura.motivo = s.motivo
        s.factura.save(update_fields=['motivo'])
        exigir(s.factura.estado_actual.declarar_incobrable(s.factura, s.motivo, usuario), 'declarar incobrable', s.factura)
        avisar_responsable(s.factura, usuario)
    elif s.tipo == 'ANULACION' and s.factura:
        s.factura.motivo = s.motivo
        s.factura.save(update_fields=['motivo'])
        exigir(s.factura.estado_actual.anular(s.factura, s.motivo, usuario), 'anular', s.factura)
        avisar_responsable(s.factura, usuario)
    elif s.tipo == 'CAMBIO_RANGO' and s.revision:
        if s.revision.fecha_efecto <= hoy():
            aplicar_revision(s.revision)
    elif s.tipo == 'VENCIMIENTO_ESPECIAL' and s.suscripcion:
        s.suscripcion.dia_vencimiento = int(s.datos.get('dia', s.suscripcion.dia_vencimiento))
        s.suscripcion.save(update_fields=['dia_vencimiento'])
    elif s.tipo == 'EXCEPCION_COMERCIAL' and s.excepcion and s.excepcion.tipo == 'NO_PRORRATEAR':
        sus = s.excepcion.suscripcion
        sus.prorrata_emitida = True     # empieza a facturar el mes siguiente sin prorrateo (FR14.3)
        sus.save(update_fields=['prorrata_emitida'])


def _deshacer(s, usuario):
    from clientes.servicios import emitir_prorrateo_pendiente
    if s.tipo in TIPOS_FACTURA and s.factura and s.factura.estado == Factura.Estado.PENDIENTE_APROBACION:
        s.factura.cambiar_estado(Factura.Estado.BORRADOR, usuario, f'Aprobación rechazada: {s.comentario_resolucion}')
    elif s.tipo == 'EXCEPCION_COMERCIAL' and s.excepcion and s.excepcion.tipo == 'NO_PRORRATEAR':
        emitir_prorrateo_pendiente(s.excepcion.suscripcion, usuario)


def reasignar(s, usuario, nuevo, nota=''):
    """Un administrador puede pasar una aprobación a un suplente; queda registrado (FR20.4)."""
    if not usuario.es_admin:
        raise AprobacionNoPermitida('Solo administración puede reasignar aprobaciones.')
    if s.estado != 'PENDIENTE':
        raise AprobacionNoPermitida('Solo se reasignan solicitudes pendientes.')
    if not nuevo.es_admin or not nuevo.activo:
        raise AprobacionNoPermitida('El suplente debe ser un administrador activo.')
    if s.requiere_superadmin and not nuevo.es_superadmin:
        raise AprobacionNoPermitida('Esta solicitud solo la puede aprobar un superadministrador.')
    anterior = s.asignado.nombre if s.asignado else 'Bandeja general'
    s.asignado = nuevo
    s.nota_reasignacion = nota[:255]
    s.save(update_fields=['asignado', 'nota_reasignacion'])
    notificar(nuevo, f'{usuario} te ha pasado una solicitud', categoria='APROBACION', detalle=f'{s.titulo} · {nota}'[:255],
              elemento=('SOLICITUD_APROBACION', s.pk))
    auditar(usuario, 'Reasignar aprobación', s.codigo, anterior, nuevo.nombre)
