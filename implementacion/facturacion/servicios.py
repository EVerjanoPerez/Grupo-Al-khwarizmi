"""Servicios de facturación: borradores, emisión, numeración, PDF, envíos, rectificativas y presupuestos."""
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import Avg, Max

from configuracion.servicios import (auditar, comprobar_periodo_abierto, config, obtener_plantilla, pie_soporte,
                                     renderizar, valores_soporte)
from nucleo.dinero import CERO, a_decimal, formato_importe, porcentaje, redondear
from nucleo.fechas import hoy
from nucleo.mensajeria import Adjunto, obtener_mensajeria

from .estados import TransicionNoPermitida, exigir
from .fabricas import FabricaFacturaPuntual, base_desde_total
from .models import Envio, Factura, LineaFactura, Presupuesto, ProductoCatalogo, SolicitudAprobacion
from .pdf import generar_pdf


class DatosIncompletos(Exception):
    def __init__(self, faltan, cliente=None):
        self.faltan, self.cliente = faltan, cliente
        super().__init__('Faltan datos fiscales obligatorios: ' + ', '.join(faltan))


class OperacionNoPermitida(Exception):
    pass


# ------------------------------------------------------------------ líneas

def leer_lineas(post):
    """Lee las líneas enviadas por el formulario (campos repetidos). Devuelve (lineas, errores)."""
    lineas, errores = [], []
    filas = zip(post.getlist('concepto'), post.getlist('cantidad'), post.getlist('precio'), post.getlist('descuento'),
                post.getlist('impuesto'), post.getlist('producto'))
    for i, (concepto, cantidad, precio, descuento, impuesto, producto) in enumerate(filas, start=1):
        concepto = (concepto or '').strip()
        if not concepto and not (precio or '').strip():
            continue
        if not concepto:
            errores.append(f'La línea {i} no tiene concepto.')
            continue
        cant, prec = a_decimal(cantidad, None), a_decimal(precio, None)
        if cant is None or cant <= 0:
            errores.append(f'La cantidad de la línea {i} no es válida.')
            continue
        if prec is None:
            errores.append(f'El precio de la línea {i} no es válido.')
            continue
        dto = a_decimal(descuento)
        if not (CERO <= dto <= 100):
            errores.append(f'El descuento de la línea {i} debe estar entre 0 y 100 %.')
            continue
        prod = ProductoCatalogo.objects.filter(pk=producto).first() if (producto or '').isdigit() else None
        lineas.append({'concepto': concepto[:200], 'cantidad': cant, 'precio_unitario': prec, 'porcentaje_descuento': dto,
                       'porcentaje_impuesto': a_decimal(impuesto, config().impuesto_defecto), 'producto': prod})
    if not lineas and not errores:
        errores.append('Añade al menos una línea.')
    return lineas, errores


def guardar_lineas(documento, lineas):
    documento.lineas.all().delete()
    clave = 'presupuesto' if isinstance(documento, Presupuesto) else 'factura'
    for orden, datos in enumerate(lineas):
        LineaFactura.objects.create(orden=orden, **{clave: documento}, **datos)


# ------------------------------------------------------------------ borradores

def crear_borrador(cliente, usuario, lineas, **datos):
    """Factura puntual en borrador (CU-28). Los borradores no consumen número (FR25)."""
    return FabricaFacturaPuntual(lineas, usuario, **datos).crear_factura(cliente)


def actualizar_borrador(factura, usuario, lineas, **datos):
    exigir(factura.estado_actual.editar(factura), 'editar', factura)
    antes = formato_importe(factura.importe_total, factura.moneda)
    for campo, valor in datos.items():
        setattr(factura, campo, valor)
    factura.moneda = factura.cliente.moneda
    guardar_lineas(factura, lineas)
    factura.recalcular_totales()
    factura.save()
    if antes != formato_importe(factura.importe_total, factura.moneda):
        auditar(usuario, 'Editar factura', f'Borrador · {factura.cliente.nombre}', antes,
                formato_importe(factura.importe_total, factura.moneda))
    return factura


def borrar_borrador(factura, usuario):
    """Solo se borran borradores que nunca se emitieron, dejando traza (FR30)."""
    exigir(factura.estado_actual.eliminar(factura), 'borrar', factura)
    if factura.numero or factura.solicitudes.exists():
        raise OperacionNoPermitida('Esta factura ya pasó por aprobación y no se puede borrar.')
    auditar(usuario, 'Borrar borrador', f'Borrador · {factura.cliente.nombre}',
            formato_importe(factura.importe_total, factura.moneda), 'Borrado')
    factura.delete()


# ------------------------------------------------------------------ aprobación y anomalías

def motivos_aprobacion(factura):
    """Operaciones sensibles que necesitan aprobación según los umbrales configurables (FR20)."""
    cfg = config()
    motivos = []
    if factura.importe_total >= cfg.umbral_aprobacion_inferior:
        motivos.append((SolicitudAprobacion.Tipo.FACTURA_IMPORTE_ALTO,
                        f'Las facturas desde {formato_importe(cfg.umbral_aprobacion_inferior, decimales=0)} necesitan aprobación.'))
    lineas = factura.lineas_ordenadas()
    if any(l.porcentaje_descuento > cfg.descuento_maximo_sin_aprobacion for l in lineas):
        motivos.append((SolicitudAprobacion.Tipo.DESCUENTO_FACTURA,
                        f'Hay un descuento mayor del {porcentaje(cfg.descuento_maximo_sin_aprobacion)} % permitido sin aprobación.'))
    if any(l.producto and l.precio_unitario != l.producto.precio_unitario for l in lineas):
        motivos.append((SolicitudAprobacion.Tipo.IMPORTE_MANUAL, 'Se ha cambiado a mano el precio de un concepto del catálogo.'))
    if factura.fecha_vencimiento and (factura.fecha_vencimiento - factura.fecha).days > max(30, cfg.plazo_pago_defecto):
        motivos.append((SolicitudAprobacion.Tipo.VENCIMIENTO_ESPECIAL, 'El vencimiento está fuera de lo habitual (más de 30 días).'))
    return motivos


def aviso_anomalia(factura):
    """Advierte si el importe se sale mucho del patrón habitual del cliente (FR24, FR63)."""
    cfg = config()
    if not cfg.deteccion_anomalias:
        return None
    if factura.importe_total >= cfg.umbral_importe_anomalo:
        return f'El importe supera los {formato_importe(cfg.umbral_importe_anomalo, decimales=0)}: revísalo antes de emitir.'
    media = (Factura.objects.filter(cliente=factura.cliente, estado__in=Factura.ESTADOS_EMITIDOS)
             .exclude(pk=factura.pk).aggregate(m=Avg('importe_total'))['m'])
    if media and media > 0 and factura.importe_total > media * 4:
        return (f'Es {factura.importe_total / media:.0f} veces más de lo que suele facturarse a este cliente '
                f'(media {formato_importe(media, factura.moneda)}).')
    return None


def solicitar_emision(factura, usuario):
    """Emite la factura o, si es una operación sensible, la envía a aprobación (CU-28)."""
    exigir(factura.estado_actual.puede_pasar_a(Factura.Estado.EMITIDA), 'emitir', factura)
    if factura.estado == Factura.Estado.PENDIENTE_APROBACION:
        raise OperacionNoPermitida('La factura ya está esperando aprobación.')
    faltan = factura.cliente.datos_fiscales_faltantes()
    if faltan:
        raise DatosIncompletos(faltan, factura.cliente)
    if not factura.lineas.exists():
        raise OperacionNoPermitida('La factura no tiene líneas.')
    comprobar_periodo_abierto(max(factura.fecha, hoy()), 'emitir la factura')
    motivos = motivos_aprobacion(factura) if factura.tipo == Factura.Tipo.PUNTUAL else []
    if motivos:
        from .aprobaciones import crear_solicitud
        tipo = motivos[0][0]
        crear_solicitud(tipo, usuario, ' '.join(m for _, m in motivos), cliente=factura.cliente, factura=factura,
                        importe=factura.importe_total, valor_texto=formato_importe(factura.importe_total, factura.moneda))
        factura.cambiar_estado(Factura.Estado.PENDIENTE_APROBACION, usuario, 'Enviada a aprobación')
        return 'PENDIENTE'
    emitir(factura, usuario)
    return 'EMITIDA'


# ------------------------------------------------------------------ emisión (FR25, FR25.1, FR27.1)

def siguiente_numero(serie):
    return (Factura.objects.filter(serie=serie).aggregate(m=Max('numero'))['m'] or 0) + 1


def _emitir_atomico(factura, usuario, fecha):
    with transaction.atomic():
        f = Factura.objects.select_for_update().get(pk=factura.pk)
        if f.numero:          # ya emitida: un doble clic o un reintento no crea otra factura ni otro número
            return f, False
        exigir(f.estado_actual.puede_pasar_a(Factura.Estado.EMITIDA), 'emitir', f)
        cfg = config()
        emision = fecha or (f.fecha if f.tipo == Factura.Tipo.RECURRENTE else hoy())
        f.fecha = f.fecha_emision = emision
        if not f.fecha_vencimiento or f.fecha_vencimiento < emision:
            f.fecha_vencimiento = emision + timedelta(days=cfg.plazo_pago_defecto)
        f.serie = cfg.serie(f.tipo, emision.year)
        f.recalcular_totales()
        for _ in range(10):
            f.numero = siguiente_numero(f.serie)
            try:
                with transaction.atomic():
                    f.save()
                break
            except IntegrityError:   # otra persona ha emitido a la vez: se toma el siguiente número
                continue
        else:
            raise OperacionNoPermitida('No se ha podido asignar un número a la factura. Inténtalo de nuevo.')
        f.pdf.save(f'{f.numero_completo}.pdf', ContentFile(generar_pdf(f)), save=True)
        f.estado_actual.emitir(f, usuario)
        if f.factura_original_id:
            original = f.factura_original
            original.estado_actual.rectificar(original, f'Rectificada por {f.numero_completo}', usuario)
        auditar(usuario, 'Emitir factura', f'Factura {f.numero_completo}', '',
                f'{f.cliente.nombre} · {formato_importe(f.importe_total, f.moneda)}')
        return f, True


def emitir(factura, usuario=None, enviar=True, fecha=None):
    f, nueva = _emitir_atomico(factura, usuario, fecha)
    if nueva and enviar:
        enviar_factura(f, usuario)
    factura.refresh_from_db()
    return f


# ------------------------------------------------------------------ envíos (FR35)

def _valores_factura(f, contacto=None):
    responsable = f.cliente.responsable
    return {'empresa': f.cliente.nombre, 'contacto': contacto.nombre.split()[0] if contacto else '',
            'numero': f.numero_completo, 'importe': formato_importe(f.importe_total, f.moneda),
            'vencimiento': f.fecha_vencimiento.strftime('%d/%m/%Y') if f.fecha_vencimiento else '',
            'responsable': responsable.nombre if responsable else '', **valores_soporte()}


def _registrar_envio(factura, contacto, canal, tipo, plantilla, asunto, cuerpo, adjuntos, original=None, etiqueta='',
                     presupuesto=None, servicio=None):
    """Un envío (EnvioFactura) a través del adaptador IMensajeria del canal, o del que se reciba."""
    destino = contacto.email if canal == 'EMAIL' else contacto.telefono
    resultado = (servicio or obtener_mensajeria(canal)).enviar(destino, asunto, cuerpo, adjuntos)
    envio = Envio.objects.create(factura=factura, presupuesto=presupuesto, plantilla=plantilla, envio_original=original,
                                 tipo=tipo, canal=canal, destinatario=destino, etiqueta=etiqueta, exitoso=resultado.exitoso,
                                 estado=Envio.Estado.ENVIADO if resultado.exitoso else Envio.Estado.FALLIDO,
                                 detalle_error='' if resultado.exitoso else resultado.detalle[:255])
    if original and original.estado == Envio.Estado.FALLIDO:
        original.estado = Envio.Estado.REINTENTADO
        original.save(update_fields=['estado'])
    return envio


def enviar_factura(factura, usuario=None, contacto=None, reintento=False):
    """Envía la factura emitida por email a los contactos de facturación y, si han consentido,
    por WhatsApp. Cada intento queda registrado (FR35.1). Si rebota, se abre una incidencia de
    entrega y se avisa al responsable, sin duplicar la factura (FR35.2)."""
    if not factura.numero:
        raise OperacionNoPermitida('Solo se pueden enviar facturas emitidas.')
    contactos = [contacto] if contacto else factura.cliente.contactos_facturacion()
    envios = []
    adjunto = [Adjunto(f'{factura.numero_completo}.pdf', leer_pdf(factura))]
    for c in contactos:
        for canal in ('EMAIL', 'WHATSAPP'):
            if canal == 'EMAIL' and not (c.recibe_email and c.email):
                continue
            if canal == 'WHATSAPP' and not (c.consiente_whatsapp and c.telefono):
                continue
            plantilla = obtener_plantilla('EMISION_FACTURA', c.idioma, canal) or obtener_plantilla('EMISION_FACTURA', c.idioma)
            valores = _valores_factura(factura, c)
            asunto, _, _ = renderizar(plantilla.asunto if plantilla else 'Factura {numero}', valores)
            cuerpo, _, _ = renderizar(plantilla.cuerpo if plantilla else 'Adjuntamos la factura {numero}.', valores)
            original = None
            if reintento:
                original = factura.envios.filter(tipo=Envio.Tipo.FACTURA, canal=canal, envio_original__isnull=True).first()
            envios.append(_registrar_envio(factura, c, canal, Envio.Tipo.FACTURA, plantilla, asunto,
                                           cuerpo + pie_soporte(c.idioma), adjunto, original))
    fallidos = [e for e in envios if not e.exitoso and e.canal == 'EMAIL']
    if not envios or (fallidos and not any(e.exitoso and e.canal == 'EMAIL' for e in envios)):
        motivo = fallidos[0].detalle_error if fallidos else 'El cliente no tiene ningún contacto de facturación con email.'
        _incidencia_entrega(factura, motivo, usuario)
    else:
        auditar(usuario, 'Enviar factura', f'Factura {factura.numero_completo}', '',
                ', '.join(f'{e.get_canal_display()} {e.destinatario}' for e in envios if e.exitoso))
    return envios


def _incidencia_entrega(factura, motivo, usuario):
    from cobros.models import Incidencia
    from usuarios.servicios import notificar
    responsable = factura.cliente.responsable or usuario
    if responsable and not factura.incidencias.filter(tipo=Incidencia.Tipo.ENTREGA, fecha_cierre__isnull=True).exists():
        Incidencia.objects.create(responsable=responsable, abierta_por=None, cliente=factura.cliente, factura=factura,
                                  tipo=Incidencia.Tipo.ENTREGA, titulo='No se ha podido enviar la factura',
                                  descripcion=motivo, prioridad=Incidencia.Prioridad.ALTA)
    if responsable:
        notificar(responsable, f'No se pudo enviar {factura.numero_completo} a {factura.cliente.nombre}', categoria='ENVIO',
                  prioridad='ALTA', detalle=f'Revisa el email de contacto · {motivo}'[:255], elemento=('CLIENTE', factura.cliente_id))
    auditar(usuario, 'Envío fallido', f'Factura {factura.numero_completo}', '', motivo)


def leer_pdf(factura):
    """Devuelve el PDF guardado al emitir (nunca se regenera). Los borradores se generan al vuelo."""
    if factura.pdf:
        with factura.pdf.open('rb') as fh:
            return fh.read()
    return generar_pdf(factura)


# ------------------------------------------------------------------ avisos al responsable (FR44, FR46)

AVISOS_ESTADO = {
    'PAGADA': ('PAGO', 'MEDIA', '{cliente} ha pagado {numero}'),
    'VENCIDA': ('VENCIMIENTO', 'ALTA', 'Ha vencido la factura {numero}'),
    'INCOBRABLE': ('SISTEMA', 'MEDIA', 'Declarada incobrable la factura {numero}'),
    'ANULADA': ('SISTEMA', 'MEDIA', 'Anulada la factura {numero}'),
}


def avisar_responsable(factura, usuario=None):
    """Avisa al responsable del cliente cuando su factura queda pagada, vencida, incobrable o
    anulada. No se avisa a quien hizo el cambio, salvo de un vencimiento."""
    from usuarios.servicios import notificar
    responsable = factura.cliente.responsable
    if factura.estado not in AVISOS_ESTADO or not responsable:
        return
    if usuario and usuario == responsable and factura.estado != Factura.Estado.VENCIDA:
        return
    categoria, prioridad, texto = AVISOS_ESTADO[factura.estado]
    notificar(responsable, texto.format(cliente=factura.cliente.nombre, numero=factura.numero_completo),
              categoria=categoria, prioridad=prioridad,
              detalle=f'{factura.cliente.nombre} · {formato_importe(factura.importe_total, factura.moneda)}',
              elemento=('FACTURA', factura.pk))


# ------------------------------------------------------------------ rectificativas, anulación e incobrables

def fijar_importe_rectificativa(rect, importe_correcto, concepto=''):
    """Cambio indicado sobre el borrador de la rectificativa (CU-21, pasos 4 y 5): una sola línea
    por la diferencia entre el importe correcto y el de la original (negativa si es a favor del
    cliente)."""
    original = rect.factura_original
    diferencia = redondear(a_decimal(importe_correcto) - original.importe_total)
    lineas_orig = original.lineas_ordenadas()
    tasa = lineas_orig[0].porcentaje_impuesto if lineas_orig else config().impuesto_defecto
    texto = f'Rectificación de {original.numero_completo}' + (f' · {concepto}' if concepto else '')
    guardar_lineas(rect, [{'concepto': texto, 'cantidad': 1, 'precio_unitario': base_desde_total(diferencia, tasa),
                           'porcentaje_descuento': CERO, 'porcentaje_impuesto': tasa}])
    rect.recalcular_totales()
    rect.save()
    return rect


def crear_rectificativa(original, usuario, importe_correcto, concepto, motivo):
    """Crea la rectificativa vinculada y la envía a aprobación (FR29)."""
    exigir(original.rectificable, 'rectificar', original)
    if original.rectificativas.exclude(estado__in=['RECTIFICADA', 'ANULADA']).filter(numero__isnull=True).exists():
        raise OperacionNoPermitida('Ya hay una rectificativa de esta factura esperando aprobación.')
    importe_correcto = a_decimal(importe_correcto, None)
    if importe_correcto is None or importe_correcto < 0:
        raise OperacionNoPermitida('Indica el importe correcto de la factura.')
    if importe_correcto == original.importe_total:
        raise OperacionNoPermitida('El importe correcto es igual al original: no hay nada que rectificar.')
    rect = original.crear_rectificativa(motivo, usuario)
    fijar_importe_rectificativa(rect, importe_correcto, concepto)
    from .aprobaciones import crear_solicitud
    crear_solicitud(SolicitudAprobacion.Tipo.RECTIFICATIVA, usuario, motivo, cliente=original.cliente, factura=rect,
                    importe=rect.importe_total, valor_texto=formato_importe(rect.importe_total, rect.moneda),
                    datos={'original': original.numero_completo})
    rect.cambiar_estado(Factura.Estado.PENDIENTE_APROBACION, usuario, 'Rectificativa enviada a aprobación')
    return rect


def solicitar_cierre_deuda(factura, usuario, accion, motivo):
    """Anular o declarar incobrable una factura: con motivo y aprobación (FR40)."""
    destino = Factura.Estado.INCOBRABLE if accion == 'INCOBRABLE' else Factura.Estado.ANULADA
    exigir(factura.estado_actual.puede_pasar_a(destino), 'anular o declarar incobrable', factura)
    if not usuario.es_admin:
        raise OperacionNoPermitida('Solo un administrador puede anular o declarar incobrable una factura.')
    if factura.solicitudes.filter(estado='PENDIENTE', tipo__in=['ANULACION', 'INCOBRABLE']).exists():
        raise OperacionNoPermitida('Ya hay una solicitud pendiente para esta factura.')
    if not motivo.strip():
        raise OperacionNoPermitida('Indica el motivo.')
    from .aprobaciones import crear_solicitud
    tipo = SolicitudAprobacion.Tipo.INCOBRABLE if accion == 'INCOBRABLE' else SolicitudAprobacion.Tipo.ANULACION
    return crear_solicitud(tipo, usuario, motivo, cliente=factura.cliente, factura=factura, importe=factura.pendiente,
                           valor_texto=formato_importe(factura.pendiente, factura.moneda))


# ------------------------------------------------------------------ presupuestos (FR33)

def crear_presupuesto(cliente, usuario, lineas, valido_hasta=None, notas=''):
    cfg = config()
    serie = cfg.serie('PRESUPUESTO')
    for _ in range(10):
        numero = (Presupuesto.objects.filter(serie=serie).aggregate(m=Max('numero'))['m'] or 0) + 1
        try:
            with transaction.atomic():
                p = Presupuesto.objects.create(cliente=cliente, serie=serie, numero=numero, moneda=cliente.moneda,
                                               valido_hasta=valido_hasta or hoy() + timedelta(days=30), notas=notas,
                                               creado_por=usuario)
            break
        except IntegrityError:
            continue
    guardar_lineas(p, lineas)
    auditar(usuario, 'Crear presupuesto', f'Presupuesto {p.numero_completo}', '', cliente.nombre)
    return p


def enviar_presupuesto(presupuesto, usuario, servicio=None):
    contacto = presupuesto.cliente.contacto_principal
    if not contacto or not contacto.email:
        raise OperacionNoPermitida('El cliente no tiene ningún contacto con email.')
    plantilla = obtener_plantilla('ENVIO_PRESUPUESTO', contacto.idioma)
    valores = {'empresa': presupuesto.cliente.nombre, 'contacto': contacto.nombre.split()[0], 'numero': presupuesto.numero_completo,
               'importe': formato_importe(presupuesto.total, presupuesto.moneda),
               'validez': presupuesto.valido_hasta.strftime('%d/%m/%Y') if presupuesto.valido_hasta else '', **valores_soporte()}
    asunto, _, _ = renderizar(plantilla.asunto if plantilla else 'Presupuesto {numero}', valores)
    cuerpo, _, _ = renderizar(plantilla.cuerpo if plantilla else 'Adjuntamos el presupuesto {numero}.', valores)
    envio = _registrar_envio(None, contacto, 'EMAIL', Envio.Tipo.PRESUPUESTO, plantilla, asunto, cuerpo + pie_soporte(contacto.idioma),
                             [Adjunto(f'{presupuesto.numero_completo}.pdf', generar_pdf(presupuesto, es_presupuesto=True))],
                             presupuesto=presupuesto, servicio=servicio)
    if not envio.exitoso:
        raise OperacionNoPermitida(f'No se ha podido enviar: {envio.detalle_error}')
    presupuesto.estado = Presupuesto.Estado.ENVIADO
    presupuesto.fecha_envio = hoy()
    presupuesto.save()
    auditar(usuario, 'Enviar presupuesto', f'Presupuesto {presupuesto.numero_completo}', '', contacto.email)


def responder_presupuesto(presupuesto, usuario, aceptado, evidencia=None):
    """Para marcarlo aceptado o rechazado hace falta una evidencia adjunta (FR33)."""
    if presupuesto.estado in (Presupuesto.Estado.ACEPTADO, Presupuesto.Estado.RECHAZADO):
        raise OperacionNoPermitida('El presupuesto ya tiene respuesta.')
    if evidencia:
        presupuesto.evidencia.save(evidencia.name, evidencia, save=False)
    if not presupuesto.evidencia:
        raise OperacionNoPermitida('Adjunta la evidencia de la respuesta del cliente (email, firma…).')
    presupuesto.estado = Presupuesto.Estado.ACEPTADO if aceptado else Presupuesto.Estado.RECHAZADO
    presupuesto.fecha_respuesta = hoy()
    presupuesto.save()
    auditar(usuario, 'Respuesta de presupuesto', f'Presupuesto {presupuesto.numero_completo}', 'Enviado',
            presupuesto.get_estado_display())


def convertir_en_factura(presupuesto, usuario):
    """Convierte el presupuesto aceptado en una factura reutilizando sus líneas; cada documento
    conserva su identidad."""
    if presupuesto.factura_id:
        return presupuesto.factura
    if presupuesto.estado != Presupuesto.Estado.ACEPTADO:
        raise OperacionNoPermitida('Solo se pueden convertir los presupuestos aceptados.')
    lineas = [{'concepto': l.concepto, 'cantidad': l.cantidad, 'precio_unitario': l.precio_unitario,
               'porcentaje_descuento': l.porcentaje_descuento, 'porcentaje_impuesto': l.porcentaje_impuesto,
               'producto': l.producto} for l in presupuesto.lineas_ordenadas()]
    f = crear_borrador(presupuesto.cliente, usuario, lineas, notas=f'Según presupuesto {presupuesto.numero_completo}')
    presupuesto.factura = f
    presupuesto.save(update_fields=['factura'])
    auditar(usuario, 'Convertir presupuesto', f'Presupuesto {presupuesto.numero_completo}', '', 'Factura en borrador')
    return f


__all__ = ['DatosIncompletos', 'OperacionNoPermitida', 'TransicionNoPermitida']
