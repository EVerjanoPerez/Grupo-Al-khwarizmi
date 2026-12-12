"""Generación mensual de facturas recurrentes (FR23, CU-29).

Es idempotente: la restricción única (suscripción, mes) impide facturar dos veces el mismo mes, así
que si el servidor se cae a medianoche basta con volver a ejecutarla (NFR10). Si falla un cliente,
el resto sigue procesándose y el fallo queda identificado y notificado (FR23.1, NFR11)."""
from django.db import IntegrityError, transaction

from configuracion.models import EjecucionProceso
from configuracion.servicios import registrar_proceso
from nucleo.dinero import CERO
from nucleo.fechas import mes_clave, nombre_mes, primer_dia, sumar_meses, ultimo_dia

from .fabricas import FabricaFacturaRecurrente
from .models import Factura
from .servicios import DatosIncompletos, emitir


def facturar_mes(suscripcion, mes, fabrica=None, usuario=None, enviar=True):
    """Devuelve ('creada', factura) o ('omitida', motivo). Lanza excepción si hay un error. La
    fábrica se inyecta (Factory Method); si no se indica, se usa la de facturas recurrentes."""
    s, cliente = suscripcion, suscripcion.cliente
    clave = mes_clave(mes)
    if Factura.objects.filter(suscripcion=s, mes_facturado=clave, tipo=Factura.Tipo.RECURRENTE).exists():
        return 'omitida', 'ya estaba generada'
    if s.estado == s.Estado.CANCELADA or (s.fecha_fin and s.fecha_fin < mes):
        return 'omitida', 'baja efectiva'
    if s.fecha_inicio > mes:
        return 'omitida', 'alta posterior al día 1 (se factura con prorrateo)'
    if s.esta_en_pausa(mes):
        return 'omitida', 'suscripción pausada'
    if cliente.eliminado or cliente.estado == cliente.Estado.BAJA or cliente.bloqueado:
        return 'omitida', 'cliente inactivo o bloqueado'
    faltan = cliente.datos_fiscales_faltantes()
    if faltan:
        raise DatosIncompletos(faltan, cliente)
    cuota = s.cuota_para(mes)
    for exc in s.excepciones_vigentes(mes):
        cuota = exc.aplicar(cuota)
    if cuota <= CERO:
        return 'omitida', 'mes gratuito'
    try:
        with transaction.atomic():
            factura = (fabrica or FabricaFacturaRecurrente(s, mes, usuario=usuario)).crear_factura(cliente)
    except IntegrityError:
        return 'omitida', 'ya estaba generada'
    emitir(factura, usuario, enviar=enviar, fecha=factura.fecha)
    return 'creada', factura


def generar_mensual(mes, usuario=None, enviar=True):
    from clientes.models import Suscripcion
    from usuarios.servicios import notificar, notificar_admins
    mes = primer_dia(mes)
    with registrar_proceso(EjecucionProceso.Tipo.GENERACION_MENSUAL, mes_clave(mes), usuario) as ej:
        omitidas, errores = [], []
        subs = (Suscripcion.objects.select_related('cliente', 'cliente__responsable')
                .exclude(estado=Suscripcion.Estado.CANCELADA).filter(fecha_inicio__lte=ultimo_dia(mes)))
        for s in subs:
            try:
                resultado, dato = facturar_mes(s, mes, FabricaFacturaRecurrente(s, mes, usuario=usuario), usuario, enviar)
            except Exception as e:  # noqa: BLE001 - el fallo de un cliente no detiene al resto
                ej.total_errores += 1
                errores.append(f'{s.cliente.nombre}: {e}')
                if s.cliente.responsable:
                    notificar(s.cliente.responsable, f'No se pudo generar la factura de {s.cliente.nombre}',
                              categoria='SISTEMA', prioridad='ALTA', detalle=str(e)[:200], elemento=('CLIENTE', s.cliente_id))
                continue
            if resultado == 'creada':
                ej.total_generadas += 1
            else:
                ej.total_omitidas += 1
                if dato != 'ya estaba generada':
                    omitidas.append(f'{s.cliente.nombre}: {dato}')
        ej.detalle_errores = '\n'.join(errores + [f'(omitida) {o}' for o in omitidas])
        ej.resumen = f'{nombre_mes(mes)} · {ej.total_generadas} facturas · {ej.total_errores} errores'
    if ej.total_generadas or ej.total_errores:
        notificar_admins(f'Generación mensual terminada: {ej.total_generadas} facturas', categoria='SISTEMA',
                         prioridad='ALTA' if ej.total_errores else 'BAJA',
                         detalle=f'{nombre_mes(mes)} · {ej.total_errores} errores', elemento=('PROCESO', ej.pk))
    return ej


def meses_pendientes(desde, hasta):
    m = primer_dia(desde)
    while m <= hasta:
        yield m
        m = sumar_meses(m, 1)
