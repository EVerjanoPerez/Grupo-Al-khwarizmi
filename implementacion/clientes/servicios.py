"""Servicios de clientes y suscripciones (CU-05, CU-06, CU-07, CU-08, CU-14, CU-17, CU-18, CU-25, CU-26, CU-36)."""
import csv
import hashlib
import io
from datetime import timedelta
from decimal import Decimal

from django.db import transaction

from configuracion.models import TarifaRango
from configuracion.servicios import auditar, config
from nucleo.dinero import CERO, a_decimal, formato_importe, porcentaje, redondear
from nucleo.fechas import hoy, primer_dia, sumar_meses, ultimo_dia
from nucleo.validadores import email_valido, nif_valido
from usuarios.models import DelegacionTemporal, Usuario
from usuarios.servicios import notificar

from .models import (PAISES, SECTORES, Cliente, ClienteEtiqueta, ContactoCliente, ExcepcionComercial, RevisionRango,
                     Suscripcion)


class OperacionCliente(Exception):
    pass


CAMPOS_FISCALES = ['razon_social', 'nif', 'direccion_fiscal', 'codigo_postal', 'ciudad', 'pais']


# ------------------------------------------------------------------ alta y edición

def posibles_duplicados(nif, excluir=None):
    """Busca clientes con el mismo identificador fiscal (FR5.3). No fusiona nunca."""
    nif = (nif or '').upper().replace(' ', '').replace('-', '')
    if not nif:
        return Cliente.objects.none()
    qs = Cliente.objects.filter(nif__iexact=nif)
    return qs.exclude(pk=excluir.pk) if excluir else qs


def guardar_etiquetas(cliente, texto):
    nombres = {e.strip()[:40] for e in (texto or '').replace(';', ',').split(',') if e.strip()}
    cliente.etiquetas.exclude(etiqueta__in=nombres).delete()
    for n in nombres:
        ClienteEtiqueta.objects.get_or_create(cliente=cliente, etiqueta=n)


@transaction.atomic
def crear_cliente(datos, contacto, etiquetas, usuario):
    cliente = Cliente(**datos, creado_por=usuario)
    cliente.nif = cliente.nif.upper().replace(' ', '').replace('-', '')
    cliente.save()
    if contacto and contacto.get('nombre'):
        ContactoCliente.objects.create(cliente=cliente, funcion=ContactoCliente.Funcion.FACTURACION, **contacto)
    guardar_etiquetas(cliente, etiquetas)
    auditar(usuario, 'Alta de cliente', cliente.nombre, '', f'{cliente.razon_social} · {cliente.nif}')
    if cliente.responsable and cliente.responsable != usuario:
        notificar(cliente.responsable, 'Nuevo cliente asignado', categoria='ASIGNACION', detalle=cliente.nombre,
                  elemento=('CLIENTE', cliente.pk))
    return cliente


def actualizar_cliente(cliente, datos, etiquetas, usuario):
    """Los cambios de datos fiscales quedan auditados (FR6)."""
    original = Cliente.objects.get(pk=cliente.pk)
    cambios = []
    for campo, valor in datos.items():
        if getattr(original, campo) != valor:
            cambios.append((campo, getattr(original, campo), valor))
        setattr(cliente, campo, valor)
    cliente.save()
    if etiquetas is not None:
        guardar_etiquetas(cliente, etiquetas)
    for campo, antes, despues in cambios:
        operacion = 'Cambiar datos fiscales' if campo in CAMPOS_FISCALES else 'Editar cliente'
        auditar(usuario, operacion, f'{cliente.nombre} · {Cliente._meta.get_field(campo).verbose_name}', antes, despues)
    return cambios


def guardar_contacto(cliente, contacto, datos, usuario):
    """Avisa si se desactiva el único contacto de facturación de un cliente activo (FR6.3)."""
    nuevo = contacto is None
    contacto = contacto or ContactoCliente(cliente=cliente)
    era_facturacion = not nuevo and contacto.activo and contacto.funcion == 'FACTURACION'
    for campo, valor in datos.items():
        setattr(contacto, campo, valor)
    deja_de_ser = era_facturacion and (not contacto.activo or contacto.funcion != 'FACTURACION')
    if deja_de_ser and cliente.estado == 'ACTIVO':
        otros = [c for c in cliente.contactos_facturacion() if c.pk != contacto.pk]
        if not otros:
            raise OperacionCliente('Es el único contacto de facturación de un cliente activo. Añade otro antes.')
    contacto.save()
    auditar(usuario, 'Alta de contacto' if nuevo else 'Editar contacto', f'{cliente.nombre} · {contacto.nombre}', '',
            f'{contacto.email} {contacto.telefono}'.strip())
    return contacto


# ------------------------------------------------------------------ suscripción (FR14)

def previsualizar_alta(cliente, fecha_inicio, no_prorratear=False):
    """Calcula lo que va a ocurrir antes de confirmar el alta (FR5.1, FR14.2)."""
    cuota = cliente.tarifa_rango.cuota_mensual
    s = Suscripcion(cliente=cliente, cuota_mensual=cuota, fecha_inicio=fecha_inicio, plan='Pro')
    calendario = []
    if fecha_inicio.day != 1 and not no_prorratear:
        dias = (ultimo_dia(fecha_inicio) - fecha_inicio).days + 1
        importe = redondear(cuota * Decimal(dias) / Decimal(ultimo_dia(fecha_inicio).day))
        cuando = 'Hoy' if fecha_inicio <= hoy() else fecha_inicio.strftime('%d/%m/%Y')
        calendario.append((f'{cuando} · {fecha_inicio.day} al {ultimo_dia(fecha_inicio).day}',
                           f'Prorrateo de {dias} días', importe))
    primero = fecha_inicio if fecha_inicio.day == 1 else sumar_meses(primer_dia(fecha_inicio), 1)
    for i in range(2 if calendario else 3):
        m = sumar_meses(primero, i)
        calendario.append((m.strftime('1 de %m/%Y'), 'Primera mensualidad completa' if i == 0 else 'Mensualidad', cuota))
    return {'suscripcion': s, 'cuota': cuota, 'calendario': calendario, 'faltan': cliente.datos_fiscales_faltantes()}


@transaction.atomic
def activar_recurrente(cliente, usuario, fecha_inicio, plan='Pro', dia_vencimiento=None, no_prorratear=False):
    """Activa la facturación recurrente (CU-06). Impide hacerlo sin datos fiscales (FR14.4)."""
    faltan = cliente.datos_fiscales_faltantes()
    if faltan:
        raise OperacionCliente('Faltan datos para poder facturar: ' + ', '.join(faltan) + '.')
    if cliente.suscripciones.exclude(estado=Suscripcion.Estado.CANCELADA).exists():
        raise OperacionCliente('El cliente ya tiene una suscripción en curso.')
    cfg = config()
    dia_defecto = cfg.plazo_pago_defecto
    dia = dia_vencimiento or dia_defecto
    s = Suscripcion.objects.create(cliente=cliente, plan=plan, cuota_mensual=cliente.tarifa_rango.cuota_mensual,
                                   dia_vencimiento=dia_defecto, fecha_inicio=fecha_inicio,
                                   estado=Suscripcion.Estado.PROGRAMADA)
    from facturacion.aprobaciones import crear_solicitud
    if dia != dia_defecto:
        crear_solicitud('VENCIMIENTO_ESPECIAL', usuario, f'Vencimiento pactado el día {dia} en lugar del día {dia_defecto}.',
                        cliente=cliente, suscripcion=s, valor_texto=str(dia), datos={'dia': dia})
    if no_prorratear and fecha_inicio.day != 1:
        exc = ExcepcionComercial.objects.create(suscripcion=s, tipo=ExcepcionComercial.Tipo.NO_PRORRATEAR,
                                                motivo='Empezar a facturar el mes siguiente sin prorrateo',
                                                fecha_inicio=fecha_inicio, fecha_fin=ultimo_dia(fecha_inicio))
        _, importe = s.prorrateo()
        crear_solicitud('EXCEPCION_COMERCIAL', usuario, exc.motivo, cliente=cliente, suscripcion=s, excepcion=exc,
                        importe=importe, valor_texto=formato_importe(importe))
    auditar(usuario, 'Activar facturación recurrente', cliente.nombre, '',
            f'{plan} · {formato_importe(s.cuota_mensual)} desde {fecha_inicio:%d/%m/%Y}')
    if fecha_inicio <= hoy():
        activar_suscripcion(s, usuario)
    return s


def activar_suscripcion(s, usuario=None):
    s.estado = Suscripcion.Estado.ACTIVA
    s.save(update_fields=['estado'])
    emitir_prorrateo_pendiente(s, usuario)


def emitir_prorrateo_pendiente(s, usuario=None):
    """Factura proporcional hasta fin de mes si el alta es a mitad de mes (FR14.2), salvo que esté
    aprobada la excepción de no prorratear (FR14.3) o pendiente de aprobación."""
    s.refresh_from_db()
    if s.prorrata_emitida or s.estado != Suscripcion.Estado.ACTIVA:
        return None
    if s.fecha_inicio.day == 1:
        s.prorrata_emitida = True
        s.save(update_fields=['prorrata_emitida'])
        if s.fecha_inicio <= hoy():
            from facturacion.fabricas import FabricaFacturaRecurrente
            from facturacion.generacion import facturar_mes
            facturar_mes(s, s.fecha_inicio, FabricaFacturaRecurrente(), usuario)
        return None
    pendiente = s.excepciones.filter(tipo='NO_PRORRATEAR', solicitud__estado='PENDIENTE').exists()
    if pendiente or s.no_prorratear():
        return None
    from facturacion.fabricas import FabricaFacturaRecurrente
    from facturacion.models import Factura
    from facturacion.servicios import emitir
    if Factura.objects.filter(suscripcion=s, tipo='RECURRENTE', mes_facturado=f'{s.fecha_inicio:%Y-%m}').exists():
        s.prorrata_emitida = True
        s.save(update_fields=['prorrata_emitida'])
        return None
    f = FabricaFacturaRecurrente().crear_factura(s.cliente, usuario, suscripcion=s, mes=primer_dia(s.fecha_inicio),
                                                 desde=s.fecha_inicio)
    s.prorrata_emitida = True
    s.save(update_fields=['prorrata_emitida'])
    return emitir(f, usuario, fecha=max(s.fecha_inicio, f.fecha))


def activar_programadas(dia=None, usuario=None):
    dia = dia or hoy()
    n = 0
    for s in Suscripcion.objects.filter(estado=Suscripcion.Estado.PROGRAMADA, fecha_inicio__lte=dia):
        activar_suscripcion(s, usuario)
        n += 1
    return n


def pausar(s, usuario, desde, reactivar, motivo, aviso_dias=0):
    """Durante la pausa no se generan mensualidades; las facturas antiguas siguen su curso (FR15)."""
    if s.estado != Suscripcion.Estado.ACTIVA:
        raise OperacionCliente('Solo se puede pausar una suscripción activa.')
    if not motivo.strip():
        raise OperacionCliente('Indica el motivo de la pausa.')
    if reactivar and reactivar <= desde:
        raise OperacionCliente('La fecha de reactivación debe ser posterior al inicio de la pausa.')
    s.estado = Suscripcion.Estado.PAUSADA
    s.fecha_inicio_pausa, s.fecha_reactivacion_prevista = desde, reactivar
    s.motivo_pausa, s.aviso_reactivacion_dias = motivo, aviso_dias
    s.save()
    auditar(usuario, 'Pausar suscripción', s.cliente.nombre, 'Activa',
            f'Pausada desde {desde:%d/%m/%Y}' + (f' hasta {reactivar:%d/%m/%Y}' if reactivar else ''))


def reactivar(s, usuario):
    if s.estado != Suscripcion.Estado.PAUSADA:
        raise OperacionCliente('La suscripción no está pausada.')
    s.estado = Suscripcion.Estado.ACTIVA
    s.fecha_reactivacion_prevista = hoy() if not s.fecha_reactivacion_prevista else min(s.fecha_reactivacion_prevista, hoy())
    s.save()
    auditar(usuario, 'Reactivar suscripción', s.cliente.nombre, 'Pausada', 'Activa')


def revisar_pausas(dia=None):
    """Avisa al responsable antes de la reactivación y la reactiva al llegar la fecha (FR15.1)."""
    dia = dia or hoy()
    for s in Suscripcion.objects.filter(estado=Suscripcion.Estado.PAUSADA, fecha_reactivacion_prevista__isnull=False):
        resp = s.cliente.responsable
        aviso = s.fecha_reactivacion_prevista - timedelta(days=s.aviso_reactivacion_dias)
        if s.aviso_reactivacion_dias and dia == aviso and resp:
            notificar(resp, f'En {s.aviso_reactivacion_dias} días termina la pausa de {s.cliente.nombre}', categoria='VENCIMIENTO',
                      elemento=('CLIENTE', s.cliente_id))
        if s.fecha_reactivacion_prevista <= dia:
            reactivar(s, None)
            if resp:
                notificar(resp, f'Termina la pausa de {s.cliente.nombre}', categoria='VENCIMIENTO', prioridad='ALTA',
                          detalle='La suscripción se ha reactivado hoy', elemento=('CLIENTE', s.cliente_id))


def solicitar_baja(cliente, usuario, fecha, motivo, comentario=''):
    """La deuda no bloquea la baja y la baja no borra la deuda (FR16, FR16.1)."""
    s = cliente.suscripcion
    if not s or s.estado == Suscripcion.Estado.CANCELADA:
        raise OperacionCliente('El cliente no tiene una suscripción en curso.')
    s.fecha_fin = fecha
    s.motivo_baja = f'{motivo} · {comentario}'.strip(' ·')[:255]
    s.save()
    auditar(usuario, 'Solicitar baja', cliente.nombre, s.get_estado_display(), f'Baja efectiva el {fecha:%d/%m/%Y} · {motivo}')
    if fecha < hoy():
        aplicar_bajas(hoy())


def aplicar_bajas(dia=None):
    dia = dia or hoy()
    for s in Suscripcion.objects.filter(fecha_fin__lt=dia).exclude(estado=Suscripcion.Estado.CANCELADA):
        s.estado = Suscripcion.Estado.CANCELADA
        s.save(update_fields=['estado'])
        c = s.cliente
        c.estado, c.fecha_baja, c.motivo_baja = Cliente.Estado.BAJA, s.fecha_fin, s.motivo_baja
        c.save(update_fields=['estado', 'fecha_baja', 'motivo_baja'])
        auditar(None, 'Baja efectiva', c.nombre, 'Baja solicitada', 'Inactivo')


def reactivar_cliente(cliente, usuario):
    """Reactivar la ficha histórica de un cliente que vuelve, sin crear un duplicado (FR12)."""
    if cliente.estado != Cliente.Estado.BAJA and not cliente.eliminado:
        raise OperacionCliente('El cliente ya está activo.')
    cliente.estado, cliente.fecha_baja, cliente.eliminado = Cliente.Estado.ACTIVO, None, False
    cliente.save()
    auditar(usuario, 'Reactivar cliente', cliente.nombre, 'Inactivo', 'Activo')


def eliminar_cliente(cliente, usuario, motivo):
    """Borrado lógico: se conserva el histórico y el estado (FR13, CU-14)."""
    s = cliente.suscripcion
    if s and s.estado in (Suscripcion.Estado.ACTIVA, Suscripcion.Estado.PAUSADA, Suscripcion.Estado.PROGRAMADA) and not s.fecha_fin:
        raise OperacionCliente('Tiene una suscripción en curso: tramita antes la baja.')
    if not motivo.strip():
        raise OperacionCliente('Indica el motivo.')
    cliente.eliminado, cliente.motivo_eliminacion = True, motivo
    cliente.save(update_fields=['eliminado', 'motivo_eliminacion'])
    auditar(usuario, 'Eliminar cliente', cliente.nombre, 'Visible', f'Eliminado (lógico) · {motivo}')


# ------------------------------------------------------------------ asignación y delegación (FR4, FR4.1)

def asignar_responsable(clientes, nuevo, usuario):
    """El nuevo responsable hereda las tareas pendientes; el histórico conserva a su autor."""
    from cobros.models import Incidencia
    resultado = {'ok': 0, 'errores': []}
    for c in clientes:
        anterior = c.responsable.nombre if c.responsable else 'Sin asignar'
        c.responsable = nuevo
        c.save(update_fields=['responsable'])
        if nuevo:
            Incidencia.objects.filter(cliente=c, fecha_cierre__isnull=True).update(responsable=nuevo)
        auditar(usuario, 'Asignar cliente', c.nombre, anterior, nuevo.nombre if nuevo else 'Sin asignar')
        resultado['ok'] += 1
    if nuevo and resultado['ok'] and nuevo != usuario:
        notificar(nuevo, f'Te han asignado {resultado["ok"]} cliente{"s" if resultado["ok"] > 1 else ""}', categoria='ASIGNACION',
                  detalle=', '.join(c.nombre for c in clientes)[:200],
                  elemento=('CLIENTE', clientes[0].pk) if len(clientes) == 1 else None)
    return resultado


def crear_delegacion(titular, sustituto, desde, hasta, clientes, usuario):
    if titular == sustituto:
        raise OperacionCliente('El titular y el sustituto deben ser personas distintas.')
    if hasta < desde:
        raise OperacionCliente('La fecha de fin debe ser posterior a la de inicio.')
    if not clientes:
        raise OperacionCliente(f'{titular} no tiene clientes asignados que delegar.')
    d = DelegacionTemporal.objects.create(titular=titular, sustituto=sustituto, fecha_inicio=desde, fecha_fin=hasta,
                                          creada_por=usuario)
    d.clientes.set(clientes)
    auditar(usuario, 'Delegación temporal', f'{titular} → {sustituto}', '',
            f'{len(clientes)} clientes del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}')
    notificar(sustituto, f'Cubres los clientes de {titular} hasta el {hasta:%d/%m}', categoria='ASIGNACION',
              detalle=f'{len(clientes)} clientes delegados')
    return d


def cancelar_delegacion(d, usuario):
    """Para cancelarla antes de tiempo se adelanta la fecha de fin."""
    d.fecha_fin = min(d.fecha_fin, hoy() - timedelta(days=1))
    if d.fecha_fin < d.fecha_inicio:
        d.fecha_inicio = d.fecha_fin
    d.save()
    auditar(usuario, 'Cancelar delegación', str(d), '', f'Termina el {d.fecha_fin:%d/%m/%Y}')


# ------------------------------------------------------------------ excepciones comerciales (FR19)

def solicitar_excepcion(s, usuario, tipo, valor, hasta, motivo, desde=None):
    if s.estado in (Suscripcion.Estado.CANCELADA,):
        raise OperacionCliente('La suscripción está cancelada.')
    if not motivo.strip():
        raise OperacionCliente('Indica el motivo.')
    desde = desde or max(primer_dia(sumar_meses(hoy(), 1)), s.fecha_inicio)
    if hasta < desde:
        raise OperacionCliente('La fecha de fin debe ser posterior al inicio.')
    if tipo == 'DESCUENTO' and not (CERO < (valor or CERO) <= 100):
        raise OperacionCliente('El descuento debe estar entre 0 y 100 %.')
    if tipo == 'PRECIO_PACTADO' and not valor:
        raise OperacionCliente('Indica el precio pactado.')
    exc = ExcepcionComercial.objects.create(suscripcion=s, tipo=tipo, valor=valor, motivo=motivo, fecha_inicio=desde, fecha_fin=hasta)
    meses = afectadas(desde, hasta)
    cuota = s.cuota_actual
    impacto = sum((exc.aplicar(cuota) - cuota for _ in range(meses)), CERO)
    from facturacion.aprobaciones import crear_solicitud
    if tipo == 'DESCUENTO':
        valor_texto = f'−{porcentaje(valor)} %'
    elif tipo == 'PRECIO_PACTADO':
        valor_texto = formato_importe(valor)
    else:
        valor_texto = 'Mes gratis'
    crear_solicitud('EXCEPCION_COMERCIAL', usuario, motivo, cliente=s.cliente, suscripcion=s, excepcion=exc,
                    importe=abs(impacto), valor_texto=valor_texto,
                    datos={'impacto': str(impacto), 'meses': meses, 'cuota': str(cuota), 'cuota_nueva': str(exc.aplicar(cuota)),
                           'hasta': hasta.strftime('%d/%m/%Y')})
    return exc


def afectadas(desde, hasta):
    n, m = 0, primer_dia(desde)
    while m <= hasta:
        n += 1
        m = sumar_meses(m, 1)
    return n


# ------------------------------------------------------------------ revisión anual de rango (FR18)

def pendientes_revision(usuario=None):
    """Campaña anual: clientes activos sin revisión este año."""
    from .models import clientes_visibles
    anio = hoy().year
    qs = clientes_visibles(usuario) if usuario else Cliente.objects.vigentes()
    revisados = RevisionRango.objects.filter(fecha_revision__year=anio).values_list('cliente_id', flat=True)
    return (qs.filter(estado='ACTIVO', suscripciones__estado__in=['ACTIVA', 'PAUSADA']).exclude(pk__in=revisados)
            .select_related('tarifa_rango').distinct())


def facturacion_simulada(cliente):
    """Fuente simulada del dato de facturación anual (FR18.1): determinista para cada cliente."""
    semilla = int(hashlib.sha256(f'{cliente.nif}{hoy().year}'.encode()).hexdigest()[:8], 16)
    base = cliente.tarifa_rango.facturacion_minima or Decimal('20000')
    return (base * Decimal(80 + semilla % 120) / Decimal(100)).quantize(Decimal('100'))


def registrar_revision(cliente, usuario, facturacion, fuente, fecha_dato, fecha_efecto, motivo_correccion=''):
    """Propone el rango; el cambio requiere aprobación y nunca reescribe meses anteriores (FR18.2)."""
    if facturacion is None or facturacion < 0:
        raise OperacionCliente('Indica la facturación anual del cliente.')
    nueva = TarifaRango.para_facturacion(facturacion)
    s = cliente.suscripcion
    cuota_ant = s.cuota_actual if s else cliente.tarifa_rango.cuota_mensual
    rev = RevisionRango.objects.create(cliente=cliente, tarifa_rango_anterior=cliente.tarifa_rango, tarifa_rango_nueva=nueva,
                                       facturacion_anual=facturacion, fuente_dato=fuente, fecha_dato=fecha_dato,
                                       fecha_efecto=fecha_efecto, cuota_anterior=cuota_ant, cuota_nueva=nueva.cuota_mensual,
                                       motivo_correccion=motivo_correccion, creada_por=usuario)
    if rev.cambia_rango:
        from facturacion.aprobaciones import crear_solicitud
        crear_solicitud('CAMBIO_RANGO', usuario, f'Facturación anual {formato_importe(facturacion, decimales=0)} ({fuente}).',
                        cliente=cliente, revision=rev, importe=nueva.cuota_mensual - cuota_ant,
                        valor_texto=f'{cliente.tarifa_rango} → {nueva}',
                        datos={'cuota_anterior': str(cuota_ant), 'cuota_nueva': str(nueva.cuota_mensual)})
    else:
        rev.aplicada = True
        rev.save(update_fields=['aplicada'])
    auditar(usuario, 'Revisión de rango', cliente.nombre, str(cliente.tarifa_rango), f'{nueva} · {fuente}')
    return rev


def aplicar_revision(rev):
    c = rev.cliente
    anterior = c.tarifa_rango
    c.tarifa_rango = rev.tarifa_rango_nueva
    c.save(update_fields=['tarifa_rango'])
    rev.aplicada = True
    rev.save(update_fields=['aplicada'])
    auditar(None, 'Aplicar cambio de rango', c.nombre, str(anterior), f'{rev.tarifa_rango_nueva} desde {rev.fecha_efecto:%d/%m/%Y}')


def aplicar_revisiones_pendientes(dia=None):
    dia = dia or hoy()
    for rev in RevisionRango.objects.filter(aplicada=False, fecha_efecto__lte=dia, solicitud__estado='APROBADA'):
        aplicar_revision(rev)


# ------------------------------------------------------------------ importación CSV (FR11, FR11.2)

CAMPOS_IMPORTACION = [
    ('razon_social', 'Razón social'), ('nombre_comercial', 'Nombre comercial'), ('nif', 'NIF'),
    ('direccion_fiscal', 'Dirección'), ('codigo_postal', 'Código postal'), ('ciudad', 'Ciudad'), ('pais', 'País'),
    ('sector', 'Sector'), ('rango', 'Rango de facturación'), ('contacto', 'Nombre del contacto'),
    ('email', 'Email de facturación'), ('telefono', 'Teléfono'), ('responsable', 'Responsable'), ('etiquetas', 'Etiquetas'),
    ('', 'No importar'),
]
SINONIMOS = {
    'razon_social': ['razon_social', 'razonsocial', 'empresa', 'cliente', 'nombre_fiscal', 'company'],
    'nombre_comercial': ['nombre_comercial', 'comercial_nombre', 'marca'], 'nif': ['nif', 'cif', 'vat', 'nif_cif', 'tax_id'],
    'direccion_fiscal': ['direccion', 'domicilio', 'address', 'direccion_fiscal'], 'codigo_postal': ['cp', 'codigo_postal', 'postal', 'zip'],
    'ciudad': ['ciudad', 'poblacion', 'localidad', 'city', 'municipio'], 'pais': ['pais', 'country'],
    'sector': ['sector', 'actividad'], 'rango': ['rango', 'tramo', 'tarifa'], 'contacto': ['contacto', 'persona', 'nombre_contacto'],
    'email': ['email', 'email_fact', 'correo', 'email_facturacion', 'mail'], 'telefono': ['telefono', 'tel', 'movil', 'phone'],
    'responsable': ['responsable', 'comercial', 'gestor'], 'etiquetas': ['etiquetas', 'tags'],
}


def _sin_tildes(t):
    return t.lower().strip().translate(str.maketrans('áéíóúñ ', 'aeioun_'))


def leer_csv(contenido):
    """Detecta la codificación y el separador. Devuelve (cabeceras, filas)."""
    for codificacion in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            texto = contenido.decode(codificacion)
            break
        except UnicodeDecodeError:
            continue
    muestra = texto[:2000]
    separador = ';' if muestra.count(';') > muestra.count(',') else ','
    lector = csv.reader(io.StringIO(texto), delimiter=separador)
    filas = [f for f in lector if any(c.strip() for c in f)]
    if not filas:
        raise OperacionCliente('El fichero está vacío.')
    return [c.strip() for c in filas[0]], filas[1:]


def proponer_mapeo(cabeceras):
    mapeo = []
    for c in cabeceras:
        clave = _sin_tildes(c)
        campo = next((k for k, sin in SINONIMOS.items() if clave in sin or any(clave.startswith(s) for s in sin)), '')
        mapeo.append(campo)
    return mapeo


def validar_importacion(cabeceras, filas, mapeo):
    """Previsualización con listado de errores y aviso de NIF duplicados antes de confirmar (FR11)."""
    tarifas = {t.nombre.upper(): t for t in TarifaRango.objects.all()}
    usuarios = {**{u.correo_corporativo.lower(): u for u in Usuario.objects.filter(activo=True)},
                **{u.nombre.lower(): u for u in Usuario.objects.filter(activo=True)}}
    validas, errores, vistos = [], [], set()
    for n, fila in enumerate(filas, start=2):
        d = {campo: (fila[i].strip() if i < len(fila) else '') for i, campo in enumerate(mapeo) if campo}
        nombre = d.get('razon_social') or d.get('nombre_comercial') or '(sin nombre)'
        etiqueta = f'Fila {n} · {nombre[:28]}'
        nif = (d.get('nif') or '').upper().replace(' ', '').replace('-', '')
        pais_txt = (d.get('pais') or 'ES').strip()
        pais = pais_txt.upper() if len(pais_txt) == 2 else next((c for c, nom in PAISES if nom.lower() == pais_txt.lower()), 'ES')
        resp = usuarios.get((d.get('responsable') or '').lower())
        if not d.get('razon_social'):
            errores.append((etiqueta, 'Falta la razón social', 'Error'))
        elif not nif:
            errores.append((etiqueta, 'Falta el NIF', 'Error'))
        elif not nif_valido(nif, pais):
            errores.append((etiqueta, f'El NIF {nif} no es válido', 'Error'))
        elif d.get('email') and not email_valido(d['email']):
            errores.append((etiqueta, 'Email no válido', 'Error'))
        elif nif in vistos:
            errores.append((etiqueta, 'NIF repetido dentro del fichero', 'Duplicado'))
        elif posibles_duplicados(nif).exists():
            errores.append((etiqueta, 'Ya existe un cliente con ese NIF', 'Duplicado'))
        else:
            vistos.add(nif)
            sector = d.get('sector') or 'Servicios'
            validas.append({
                'datos': {'razon_social': d['razon_social'][:150], 'nombre_comercial': d.get('nombre_comercial', '')[:150], 'nif': nif,
                          'direccion_fiscal': d.get('direccion_fiscal', '')[:200], 'codigo_postal': d.get('codigo_postal', '')[:10],
                          'ciudad': d.get('ciudad', '')[:80], 'pais': pais, 'sector': sector if sector in SECTORES else sector[:60],
                          'tarifa_rango_id': (tarifas.get((d.get('rango') or '').upper()) or TarifaRango.objects.first()).pk,
                          'responsable_id': resp.pk if resp else None},
                'contacto': {'nombre': (d.get('contacto') or d['razon_social'])[:120], 'email': d.get('email', ''),
                             'telefono': d.get('telefono', '')},
                'etiquetas': d.get('etiquetas', ''),
            })
    return validas, errores


def importar(validas, errores, usuario, nombre_fichero):
    """Cada importación queda registrada con su resumen (FR11.2). Un fallo aislado no detiene el
    resto (NFR11)."""
    creados, fallos = 0, []
    for v in validas:
        try:
            crear_cliente(v['datos'], v['contacto'], v['etiquetas'], usuario)
            creados += 1
        except Exception as e:  # noqa: BLE001
            fallos.append(f'{v["datos"]["razon_social"]}: {e}')
    rechazados = len(errores) + len(fallos)
    auditar(usuario, 'Importar clientes', nombre_fichero, '',
            f'{creados} creados · 0 actualizados · {rechazados} rechazados'
            + (' · ' + '; '.join(f'{e[0]}: {e[1]}' for e in errores[:20]) if errores else ''))
    return {'creados': creados, 'rechazados': rechazados, 'fallos': fallos}
