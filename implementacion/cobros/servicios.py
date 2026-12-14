"""Cobros y conciliación (FR42–FR45), incidencias y disputas (FR39, FR41) y recordatorios (FR38)."""
import re
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from configuracion.models import EjecucionProceso
from configuracion.servicios import (auditar, config, obtener_plantilla, pie_soporte, registrar_proceso, renderizar,
                                     valores_soporte)
from facturacion.models import Envio, Factura
from nucleo.dinero import CERO, formato_importe
from nucleo.fechas import festivos_set, hoy, siguiente_laborable
from usuarios.servicios import notificar, notificar_admins

from .models import Cobro, Incidencia


class CobroNoValido(Exception):
    pass


def facturas_abiertas(moneda=None):
    qs = Factura.objects.filter(estado__in=Factura.ESTADOS_PENDIENTES, importe_total__gt=0).select_related('cliente')
    return qs.filter(moneda=moneda) if moneda else qs


def _normalizar(texto):
    return re.sub(r'[^a-z0-9]', '', (texto or '').lower().replace('s.l.', '').replace('s.a.', ''))


# ------------------------------------------------------------------ registro de movimientos

def registrar_movimiento(cobro, usuario=None):
    """Guarda un cobro recibido de una pasarela (un Cobro sin guardar que crea su adaptador). Si el
    mismo pago llega dos veces, solo cuenta una vez (FR42.1). Devuelve (cobro, nuevo)."""
    existente = Cobro.objects.filter(referencia_externa=cobro.referencia_externa).first()
    if existente:
        return existente, False
    cobro.concepto, cobro.pagador = cobro.concepto[:200], cobro.pagador[:150]
    try:
        with transaction.atomic():
            cobro.save()
    except IntegrityError:
        return Cobro.objects.get(referencia_externa=cobro.referencia_externa), False
    auto_conciliar(cobro)
    return cobro, True


def auto_conciliar(cobro):
    """Intenta asociar el cobro a una factura. Si la coincidencia es clara, concilia; si hay dudas, lo
    deja para una persona. Nunca elige al azar entre facturas iguales (FR43)."""
    abiertas = list(facturas_abiertas(cobro.moneda))
    # 1. Referencia: el número de factura aparece en el concepto
    for numero in re.findall(r'[A-Z]-\d{4}-\d{3,}', (cobro.concepto or '').upper()):
        serie, num = numero.rsplit('-', 1)
        f = next((x for x in abiertas if x.serie == serie and x.numero == int(num)), None)
        if not f:
            continue
        if f.pendiente == cobro.importe:
            return conciliar(cobro, [f], None, 'Referencia de la factura en el concepto')
        # Importe distinto: se asocia, pero la factura no pasa a pagada (FR43.2)
        cobro.factura = f
        cobro.regla_conciliacion = 'Referencia en el concepto · importe distinto'
        cobro.sugerencia = f'El importe no cuadra con {f.numero_completo} ({formato_importe(f.pendiente, f.moneda)})'
        cobro.fecha_conciliacion = timezone.now()
        cobro.save()
        auditar(None, 'Conciliar cobro', f'Cobro {cobro.referencia_externa}', '', f'{f.numero_completo} · diferencia pendiente')
        if f.cliente.responsable:
            notificar(f.cliente.responsable, f'Cobro con diferencia en {f.numero_completo}', categoria='PAGO', prioridad='ALTA',
                      detalle=f'Recibido {formato_importe(cobro.importe, cobro.moneda)} de {formato_importe(f.pendiente, f.moneda)}',
                      elemento=('FACTURA', f.pk))
        return cobro
    # 2. Sin referencia: mismo importe y el pagador coincide con un único cliente
    mismo_importe = [f for f in abiertas if f.pendiente == cobro.importe]
    pagador = _normalizar(cobro.pagador)
    del_pagador = [f for f in mismo_importe if pagador and (pagador in _normalizar(f.cliente.razon_social)
                                                            or _normalizar(f.cliente.razon_social) in pagador)]
    if len(del_pagador) == 1:
        return conciliar(cobro, del_pagador, None, 'Importe y pagador coinciden con una sola factura')
    # 3. Dudas: queda pendiente de conciliación manual (FR43.1)
    if len(del_pagador) > 1 or len(mismo_importe) > 1:
        cobro.sugerencia = f'{max(len(del_pagador), len(mismo_importe))} facturas con el mismo importe'
    else:
        parecida = next((f for f in abiertas if pagador and pagador[:6] in _normalizar(f.cliente.razon_social)), None)
        cobro.sugerencia = (f'Puede ser {parecida.numero_completo}, pero el importe no cuadra' if parecida
                            else 'No se ha encontrado ninguna factura')
    cobro.save(update_fields=['sugerencia'])
    notificar_admins('Un cobro no coincide con ninguna factura', categoria='PAGO',
                     detalle=f'{formato_importe(cobro.importe, cobro.moneda)} · hay que conciliarlo a mano', elemento=('COBRO', cobro.pk))
    return cobro


@transaction.atomic
def conciliar(cobro, facturas, usuario, regla='Conciliación manual'):
    """Asocia el cobro a una o varias facturas. Si son varias, el cobro se reparte entre ellas."""
    if cobro.factura_id and cobro.regla_conciliacion and not cobro.regla_conciliacion.endswith('importe distinto'):
        raise CobroNoValido('Este cobro ya está conciliado. Deshaz antes la conciliación.')
    if not facturas:
        raise CobroNoValido('Elige al menos una factura.')
    facturas = list(facturas)
    restante = cobro.importe
    partes = []
    for i, f in enumerate(facturas):
        if f.moneda != cobro.moneda:
            raise CobroNoValido(f'{f.numero_completo} está en {f.moneda} y el cobro en {cobro.moneda}.')
        ultima = i == len(facturas) - 1
        parte = restante if ultima else min(f.pendiente, restante)
        if parte <= 0:
            raise CobroNoValido('El cobro no alcanza para todas las facturas elegidas.')
        partes.append((f, parte))
        restante -= parte
    ahora = timezone.now()
    primero = True
    for i, (f, parte) in enumerate(partes):
        if primero:
            c = cobro
            primero = False
        else:
            c = Cobro.objects.create(referencia_externa=f'{cobro.referencia_externa or "MAN"}#{i + 1}' if cobro.referencia_externa else None,
                                     origen=cobro.origen, fecha_cobro=cobro.fecha_cobro, importe=parte, moneda=cobro.moneda,
                                     concepto=cobro.concepto, pagador=cobro.pagador, medio=cobro.medio)
        c.importe = parte
        c.factura = f
        c.regla_conciliacion = regla
        c.conciliado_por = usuario
        c.fecha_conciliacion = ahora
        c.sugerencia = ''
        c.save()
        actualizar_estado_pago(f, usuario)
        auditar(usuario, 'Conciliar cobro', f'Cobro {c.referencia_externa or c.pk}', '',
                f'{f.numero_completo} · {formato_importe(parte, c.moneda)} · {regla}')
    return cobro


def actualizar_estado_pago(factura, usuario=None):
    """Solo pasa a «pagada» cuando lo cobrado coincide con el total (FR43.2, FR44)."""
    from facturacion.servicios import avisar_responsable
    factura = Factura.objects.get(pk=factura.pk)
    antes = factura.estado
    # Patrón State: si el estado admite cobros, él mismo la pasa a pagada cuando ya está cubierta.
    admite_cobros = factura.estado_actual.registrar_cobro(factura, usuario=usuario)
    if not admite_cobros and factura.estado == Factura.Estado.PAGADA and factura.cobrado != factura.importe_total:
        vencida = factura.fecha_vencimiento and factura.fecha_vencimiento < hoy()
        factura.cambiar_estado(Factura.Estado.VENCIDA if vencida else Factura.Estado.EMITIDA, usuario, 'Conciliación deshecha')
    if factura.estado != antes:
        avisar_responsable(factura, usuario)
    return factura


@transaction.atomic
def deshacer_conciliacion(cobro, usuario, motivo):
    """Deja constancia de quién o qué regla la hizo, quién la revierte y por qué (FR43.3)."""
    if not cobro.factura_id:
        raise CobroNoValido('El cobro no está conciliado.')
    if not motivo.strip():
        raise CobroNoValido('Indica por qué deshaces la conciliación.')
    factura = cobro.factura
    quien = cobro.conciliado_por.nombre if cobro.conciliado_por else f'regla «{cobro.regla_conciliacion}»'
    auditar(usuario, 'Deshacer conciliación', f'Cobro {cobro.referencia_externa or cobro.pk}',
            f'{factura.numero_completo} (por {quien})', f'Sin conciliar · {motivo}')
    cobro.factura = None
    cobro.regla_conciliacion = ''
    cobro.conciliado_por = None
    cobro.fecha_conciliacion = None
    cobro.sugerencia = f'Conciliación deshecha: {motivo}'[:200]
    cobro.save()
    actualizar_estado_pago(factura, usuario)


def registrar_pago_manual(factura, usuario, fecha, importe, medio, justificante):
    """Validación manual de un cobro aportando el justificante (FR44.1, CU-12)."""
    if not justificante:
        raise CobroNoValido('Sin justificante no se puede registrar el pago.')
    if factura.estado not in Factura.ESTADOS_PENDIENTES:
        raise CobroNoValido('Esta factura no tiene importe pendiente de cobro.')
    if importe is None or importe <= 0:
        raise CobroNoValido('El importe no es válido.')
    cobro = Cobro(origen=Cobro.Origen.MANUAL, fecha_cobro=fecha, importe=importe, moneda=factura.moneda, medio=medio,
                  concepto=f'Pago registrado a mano · {factura.numero_completo}', pagador=factura.cliente.razon_social,
                  registrado_por=usuario)
    cobro.justificante.save(justificante.name, justificante, save=False)
    cobro.save()
    with transaction.atomic():
        cobro.factura = factura
        cobro.regla_conciliacion = 'Validado manualmente con justificante'
        cobro.conciliado_por = usuario
        cobro.fecha_conciliacion = timezone.now()
        cobro.save()
        factura = actualizar_estado_pago(factura, usuario)
    auditar(usuario, 'Registrar pago', f'Factura {factura.numero_completo}', 'Pendiente',
            f'{formato_importe(importe, factura.moneda)} · {medio} · {factura.get_estado_display()}')
    return cobro


def consultar_pasarelas(usuario=None, simular=0):
    """Proceso de consulta de cobros (CU-11). Con `simular`, genera pagos de prueba en SANDBOX."""
    from configuracion.models import ConexionPasarela
    with registrar_proceso(EjecucionProceso.Tipo.CONSULTA_COBROS, hoy().isoformat(), usuario) as ej:
        nuevos = conciliados = 0
        for conexion in ConexionPasarela.objects.filter(activa=True):
            pasarela = conexion.obtener_cliente_api()
            movimientos = pasarela.consultar_movimientos(conexion.ultima_consulta)
            if simular and conexion.entorno == 'SANDBOX':
                movimientos += pasarela.simular_movimientos(facturas_abiertas(), simular)
            for mov in movimientos:
                try:
                    cobro, nuevo = registrar_movimiento(mov, usuario)
                except Exception as e:  # noqa: BLE001
                    ej.total_errores += 1
                    ej.detalle_errores += f'{mov.referencia_externa}: {e}\n'
                    continue
                if nuevo:
                    nuevos += 1
                    conciliados += Factura.objects.filter(pk=cobro.factura_id, estado='PAGADA').exists()
                else:
                    ej.total_omitidas += 1
            conexion.ultima_consulta = timezone.now()
            conexion.save(update_fields=['ultima_consulta'])
        ej.total_generadas = nuevos
        ej.resumen = f'{nuevos} cobros nuevos · {conciliados} conciliados solos'
    return ej


# ------------------------------------------------------------------ incidencias y disputas

def abrir_incidencia(usuario, titulo, descripcion, responsable, prioridad='MEDIA', cliente=None, factura=None,
                     es_disputa=False, pausa_recordatorios=False, fecha_revision=None):
    if factura and not cliente:
        cliente = factura.cliente
    inc = Incidencia.objects.create(abierta_por=usuario, responsable=responsable, cliente=cliente, factura=factura,
                                    titulo=titulo[:150], descripcion=descripcion, prioridad=prioridad, es_disputa=es_disputa,
                                    pausa_recordatorios=pausa_recordatorios or es_disputa, fecha_revision=fecha_revision,
                                    tipo=Incidencia.Tipo.DISPUTA if es_disputa else Incidencia.Tipo.FACTURACION)
    if responsable != usuario:
        notificar(responsable, f'Te han asignado una incidencia: {inc.titulo}', categoria='ASIGNACION',
                  prioridad='ALTA' if prioridad == 'ALTA' else 'MEDIA', detalle=cliente.nombre if cliente else '',
                  elemento=('INCIDENCIA', inc.pk))
    auditar(usuario, 'Marcar disputa' if es_disputa else 'Abrir incidencia', f'Incidencia {inc.pk}',
            '', f'{inc.titulo} · {factura.numero_completo if factura else (cliente.nombre if cliente else "")}')
    return inc


def poner_en_disputa(factura, usuario, motivo, fecha_revision, responsable):
    """Mientras dure la disputa no se envían recordatorios y la factura sigue sin cobrar (FR39)."""
    if factura.estado not in Factura.ESTADOS_PENDIENTES:
        raise CobroNoValido('Solo se puede poner en disputa una factura pendiente de cobro.')
    if factura.disputa_abierta:
        raise CobroNoValido('La factura ya está en disputa.')
    return abrir_incidencia(usuario, f'Disputa de {factura.numero_completo}', motivo, responsable, 'ALTA',
                            factura=factura, es_disputa=True, fecha_revision=fecha_revision)


def cerrar_incidencia(inc, usuario, resolucion):
    if not inc.abierta:
        raise CobroNoValido('La incidencia ya está cerrada.')
    if not resolucion.strip():
        raise CobroNoValido('Explica cómo se ha resuelto.')
    inc.resolucion = resolucion
    inc.fecha_cierre = timezone.now()
    inc.save()
    auditar(usuario, 'Cerrar incidencia', f'Incidencia {inc.pk}', 'Abierta', f'Resuelta · {resolucion[:120]}')
    if inc.responsable != usuario:
        notificar(inc.responsable, f'Cerrada la incidencia «{inc.titulo}»', categoria='SISTEMA', elemento=('INCIDENCIA', inc.pk))


# ------------------------------------------------------------------ recordatorios (FR38)

def calendario_factura(factura, cfg=None, festivos=None, maximo=6):
    """Calendario de recordatorios de una factura: uno previo, otro al vencimiento y después cada
    N días mientras no se pague. Los días no laborables pasan al siguiente laborable (FR38.1)."""
    cfg = cfg or config()
    festivos = festivos if festivos is not None else festivos_set()
    v = factura.fecha_vencimiento
    if not v:
        return []
    salida = []
    previo = v - timedelta(days=max(cfg.dia_segundo_recordatorio - cfg.dia_primer_recordatorio, 1))
    if factura.fecha_emision is None or previo > factura.fecha_emision:
        salida.append((siguiente_laborable(previo, festivos), f'Amistoso · día {cfg.dia_primer_recordatorio}', 'RECORDATORIO_PREVIO'))
    salida.append((siguiente_laborable(v, festivos), 'Al vencimiento', 'RECORDATORIO_PREVIO'))
    for i in range(1, maximo + 1):
        salida.append((siguiente_laborable(v + timedelta(days=cfg.dias_entre_recordatorios * i), festivos),
                       'Tras el vencimiento', 'RECORDATORIO_IMPAGO'))
    return salida


def calendario_ejemplo(dia_vencimiento=5):
    """Calendario resultante para un cliente de ejemplo al cambiar las reglas (FR38.2)."""
    cfg = config()
    base = hoy().replace(day=1)
    ficticia = Factura(fecha=base, fecha_emision=base, fecha_vencimiento=base.replace(day=min(dia_vencimiento, 28)))
    return [(base, 'Se emite y se envía', '')] + calendario_factura(ficticia, cfg, festivos_set(), maximo=3)


def _contactos_recordatorio(factura, cfg):
    destinos = []
    for c in factura.cliente.contactos_facturacion():
        if c.recibe_email and c.email:
            destinos.append((c, 'EMAIL'))
        if cfg.recordatorios_whatsapp and c.consiente_whatsapp and c.telefono:
            destinos.append((c, 'WHATSAPP'))
    return destinos


def programados(desde, hasta, facturas=None):
    """Recordatorios previstos entre dos fechas (pantalla 5.7)."""
    cfg, festivos = config(), festivos_set()
    salida = []
    facturas = facturas if facturas is not None else facturas_abiertas()
    for f in facturas.prefetch_related('cliente__contactos', 'incidencias'):
        pausada = f.recordatorios_pausados
        canales = sorted({canal for _, canal in _contactos_recordatorio(f, cfg)}) or ['—']
        for dia, etiqueta, _ in calendario_factura(f, cfg, festivos):
            if desde <= dia <= hasta:
                salida.append({'fecha': dia, 'factura': f, 'etiqueta': etiqueta,
                               'canal': ' y '.join({'EMAIL': 'Email', 'WHATSAPP': 'WhatsApp'}.get(c, c) for c in canales),
                               'estado': 'Omitido' if pausada else 'Programado'})
    return sorted(salida, key=lambda r: (r['fecha'], r['factura'].numero or 0))


def enviar_recordatorios(dia=None, usuario=None):
    """Envía los recordatorios que tocan hoy. No se envían si la factura está en disputa o tiene
    una incidencia que pausa los recordatorios (FR39, FR41). Es idempotente."""
    dia = dia or hoy()
    cfg, festivos = config(), festivos_set()
    with registrar_proceso(EjecucionProceso.Tipo.RECORDATORIOS_IMPAGO, dia.isoformat(), usuario) as ej:
        for f in facturas_abiertas().prefetch_related('cliente__contactos', 'incidencias'):
            for fecha, etiqueta, tipo in calendario_factura(f, cfg, festivos):
                if fecha != dia:
                    continue
                if f.recordatorios_pausados:
                    ej.total_omitidas += 1
                    continue
                if f.envios.filter(tipo=Envio.Tipo.RECORDATORIO, fecha_envio__date=dia).exists():
                    continue
                destinos = _contactos_recordatorio(f, cfg)
                if not destinos:
                    ej.total_errores += 1
                    ej.detalle_errores += f'{f.numero_completo}: el cliente no tiene contacto de facturación\n'
                    continue
                for contacto, canal in destinos:
                    plantilla = obtener_plantilla(tipo, contacto.idioma, canal) or obtener_plantilla(tipo, contacto.idioma)
                    valores = {'empresa': f.cliente.nombre, 'contacto': contacto.nombre.split()[0], 'numero': f.numero_completo,
                               'importe': formato_importe(f.pendiente, f.moneda),
                               'vencimiento': f.fecha_vencimiento.strftime('%d/%m/%Y'),
                               'responsable': f.cliente.responsable.nombre if f.cliente.responsable else '', **valores_soporte()}
                    asunto, _, _ = renderizar(plantilla.asunto if plantilla else 'Recordatorio {numero}', valores)
                    cuerpo, _, _ = renderizar(plantilla.cuerpo if plantilla else 'Te recordamos la factura {numero}.', valores)
                    from facturacion.servicios import _registrar_envio
                    envio = _registrar_envio(f, contacto, canal, Envio.Tipo.RECORDATORIO, plantilla, asunto,
                                             cuerpo + pie_soporte(contacto.idioma), [], etiqueta=etiqueta)
                    if envio.exitoso:
                        ej.total_generadas += 1
                    else:
                        ej.total_errores += 1
                        ej.detalle_errores += f'{f.numero_completo} → {envio.destinatario}: {envio.detalle_error}\n'
        ej.resumen = f'{ej.total_generadas} enviados · {ej.total_omitidas} omitidos'
    return ej


def marcar_vencidas(dia=None, usuario=None):
    from facturacion.servicios import avisar_responsable
    dia = dia or hoy()
    total = 0
    for f in Factura.objects.filter(estado=Factura.Estado.EMITIDA, fecha_vencimiento__lt=dia, importe_total__gt=0):
        f.cambiar_estado(Factura.Estado.VENCIDA, usuario, 'Ha pasado la fecha de vencimiento')
        avisar_responsable(f, usuario)
        total += 1
    return total


def revisar_disputas(dia=None):
    """Avisa al responsable cuando llega la fecha de revisión de una disputa o pausa (FR39)."""
    dia = dia or hoy()
    for inc in Incidencia.objects.filter(fecha_cierre__isnull=True, fecha_revision=dia).select_related('factura'):
        notificar(inc.responsable, f'Revisión prevista hoy: {inc.titulo}', categoria='VENCIMIENTO', prioridad='ALTA',
                  detalle=inc.cliente.nombre if inc.cliente else '', elemento=('INCIDENCIA', inc.pk))


def cobros_por_conciliar():
    return Cobro.objects.filter(Q(factura__isnull=True) | Q(regla_conciliacion__endswith='importe distinto')).order_by('-fecha_cobro')


__all__ = ['CobroNoValido', 'Decimal', 'CERO']
