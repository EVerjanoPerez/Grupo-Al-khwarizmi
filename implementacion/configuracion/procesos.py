"""Planificador de procesos automáticos (CU-19, CU-24, CU-29) y copias de seguridad (FR60).

Todos los procesos son reintentables e idempotentes: ejecutarlos dos veces el mismo día no duplica
nada (NFR10). `ejecutar_pendientes` recupera lo que no se ejecutó si el servidor estuvo caído."""
import logging
import shutil
import sqlite3
import threading
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.db.models import Count, Q, Sum
from django.utils import timezone

from nucleo.fechas import hoy, mes_clave, primer_dia

from .models import CopiaSeguridad, EjecucionProceso, PeriodoContable
from .servicios import auditar, config, registrar_proceso

log = logging.getLogger('turbineh')
_cerrojo = threading.Lock()


def tareas_diarias(dia=None, usuario=None):
    from clientes.servicios import activar_programadas, aplicar_bajas, aplicar_revisiones_pendientes, revisar_pausas
    from cobros.servicios import marcar_vencidas, revisar_disputas
    dia = dia or hoy()
    with registrar_proceso(EjecucionProceso.Tipo.ACCIONES_PROGRAMADAS, dia.isoformat(), usuario) as ej:
        pasos = [('Suscripciones programadas', lambda: activar_programadas(dia, usuario)),
                 ('Bajas efectivas', lambda: aplicar_bajas(dia)),
                 ('Fin de pausas', lambda: revisar_pausas(dia)),
                 ('Cambios de rango', lambda: aplicar_revisiones_pendientes(dia)),
                 ('Facturas vencidas', lambda: marcar_vencidas(dia, usuario)),
                 ('Revisión de disputas', lambda: revisar_disputas(dia)),
                 ('Alertas corporativas', evaluar_alertas)]
        for nombre, paso in pasos:
            try:
                paso()
                ej.total_generadas += 1
            except Exception as e:  # noqa: BLE001 - un paso que falla no detiene al resto
                ej.total_errores += 1
                ej.detalle_errores += f'{nombre}: {e}\n'
                log.exception('Fallo en %s', nombre)
        ej.resumen = f'{ej.total_generadas} tareas · {ej.total_errores} errores'
    return ej


def ya_ejecutado(tipo, clave):
    return EjecucionProceso.objects.filter(tipo_proceso=tipo, clave=clave,
                                           estado__in=['COMPLETADA', 'COMPLETADA_CON_ERRORES', 'PROCESANDO']).exists()


def ejecutar_pendientes(usuario=None, forzar=False):
    """Lanza los procesos del día y del mes que no se hayan ejecutado todavía."""
    from cobros.servicios import consultar_pasarelas, enviar_recordatorios
    from facturacion.generacion import generar_mensual
    if not _cerrojo.acquire(blocking=False):
        return []
    hechos = []
    try:
        dia = hoy()
        cfg = config()
        if forzar or not ya_ejecutado('ACCIONES_PROGRAMADAS', dia.isoformat()):
            hechos.append(tareas_diarias(dia, usuario))
        if forzar or not ya_ejecutado('GENERACION_MENSUAL', mes_clave(dia)):
            hechos.append(generar_mensual(primer_dia(dia), usuario))
        if (forzar or not ya_ejecutado('RECORDATORIOS_IMPAGO', dia.isoformat())) and timezone.localtime().time() >= cfg.hora_envios:
            hechos.append(enviar_recordatorios(dia, usuario))
        if forzar or not ya_ejecutado('CONSULTA_COBROS', dia.isoformat()):
            hechos.append(consultar_pasarelas(usuario))
        if dia.month == cfg.mes_revision_anual and not ya_ejecutado('REVISION_ANUAL', str(dia.year)):
            hechos.append(campana_revision_anual(usuario))
        ultima = CopiaSeguridad.objects.filter(verificada=True).first()
        if forzar or not ultima or ultima.fecha_creacion < timezone.now() - timedelta(days=cfg.periodicidad_copias):
            hechos.append(copia_seguridad(usuario))
        limpiar_informes_caducados()
    finally:
        _cerrojo.release()
    return hechos


def campana_revision_anual(usuario=None):
    """Lanza la campaña anual de revisión de rangos (FR18)."""
    from clientes.servicios import pendientes_revision
    from usuarios.servicios import notificar
    with registrar_proceso(EjecucionProceso.Tipo.REVISION_ANUAL, str(hoy().year), usuario) as ej:
        pendientes = list(pendientes_revision())
        por_responsable = {}
        for c in pendientes:
            if c.responsable:
                por_responsable.setdefault(c.responsable, []).append(c)
        for u, lista in por_responsable.items():
            notificar(u, f'Revisión anual de rango: {len(lista)} clientes', categoria='VENCIMIENTO',
                      detalle=', '.join(c.nombre for c in lista)[:200], elemento=('REVISION_RANGO', lista[0].pk))
        ej.total_generadas = len(pendientes)
        ej.resumen = f'{len(pendientes)} clientes a revisar'
    return ej


# ------------------------------------------------------------------ copias de seguridad (FR60)

def carpeta_copias():
    ruta = Path(settings.VAR_DIR) / 'copias'
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def copia_seguridad(usuario=None):
    """Copia la base de datos (con la API de copia en caliente de SQLite) y los documentos en un ZIP,
    y comprueba que el ZIP se puede leer."""
    cfg = config()
    with registrar_proceso(EjecucionProceso.Tipo.COPIA_SEGURIDAD, timezone.now().strftime('%Y-%m-%d %H:%M'), usuario) as ej:
        instante = timezone.localtime()
        destino = carpeta_copias() / f'copia_{instante:%Y%m%d_%H%M%S}.zip'
        temporal = carpeta_copias() / f'bd_{instante:%Y%m%d_%H%M%S}.sqlite3'
        connection.ensure_connection()
        origen = sqlite3.connect(str(settings.DATABASES['default']['NAME']))
        copia = sqlite3.connect(str(temporal))
        with copia:
            origen.backup(copia)
        origen.close()
        copia.close()
        with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(temporal, 'turbineh.sqlite3')
            docs = Path(settings.MEDIA_ROOT)
            if docs.exists():
                for f in docs.rglob('*'):
                    if f.is_file():
                        z.write(f, f'documentos/{f.relative_to(docs).as_posix()}')
        temporal.unlink(missing_ok=True)
        with zipfile.ZipFile(destino) as z:
            verificada = z.testzip() is None
        tam = destino.stat().st_size
        CopiaSeguridad.objects.create(ejecucion=ej, ruta_archivo=destino.name, tamano_bytes=tam, verificada=verificada)
        ej.total_generadas = 1
        ej.resumen = f'{"Completa" if verificada else "No verificada"} · {tam / 1024 / 1024:.1f} MB'
        if not verificada:
            ej.total_errores = 1
            ej.detalle_errores = 'El fichero de la copia no supera la verificación.'
        # Se conservan las copias de los últimos N días
        limite = timezone.now() - timedelta(days=cfg.copias_conservar_dias)
        for vieja in CopiaSeguridad.objects.filter(fecha_creacion__lt=limite):
            (carpeta_copias() / vieja.ruta_archivo).unlink(missing_ok=True)
    return ej


def restaurar_copia(copia, usuario=None):
    """Procedimiento de restauración (ver README): se usa desde `manage.py restaurar_copia <id>` con
    el servidor parado. Sustituye la base de datos y los documentos por los de la copia."""
    ruta = carpeta_copias() / copia.ruta_archivo
    if not ruta.exists():
        raise FileNotFoundError(f'No existe el fichero {ruta}')
    bd = Path(settings.DATABASES['default']['NAME'])
    seguridad = bd.with_suffix(f'.antes_de_restaurar_{timezone.localtime():%Y%m%d%H%M%S}')
    connection.close()
    shutil.copy2(bd, seguridad)
    with zipfile.ZipFile(ruta) as z:
        with z.open('turbineh.sqlite3') as fuente, open(bd, 'wb') as dest:
            shutil.copyfileobj(fuente, dest)
        docs = Path(settings.MEDIA_ROOT)
        for nombre in z.namelist():
            if nombre.startswith('documentos/'):
                destino = docs / nombre[len('documentos/'):]
                destino.parent.mkdir(parents=True, exist_ok=True)
                with z.open(nombre) as fuente, open(destino, 'wb') as dest:
                    shutil.copyfileobj(fuente, dest)
    copia = CopiaSeguridad.objects.filter(ruta_archivo=copia.ruta_archivo).first()
    if copia:
        CopiaSeguridad.objects.filter(pk=copia.pk).update(fecha_restauracion=timezone.now(), usuario_restaura=usuario)
    auditar(usuario, 'Restaurar copia', copia.ruta_archivo if copia else ruta.name, '', 'Restaurada')
    return seguridad


def limpiar_informes_caducados():
    """Los informes generados se conservan un tiempo configurable (FR53.2). Los documentos contables
    (PDF de facturas) no se borran nunca."""
    from informes.models import Informe
    limite = timezone.now() - timedelta(days=config().informes_conservar_dias)
    for inf in Informe.objects.filter(fecha_generacion__lt=limite, tipo='LISTADO').exclude(archivo=''):
        inf.archivo.delete(save=False)
        inf.archivo = ''
        inf.save(update_fields=['archivo'])


# ------------------------------------------------------------------ alertas corporativas (FR47)

def evaluar_alertas():
    from clientes.models import Cliente
    from cobros.models import Cobro
    from facturacion.models import Envio, Factura
    from usuarios.models import AlertaCorporativa, Notificacion
    from usuarios.servicios import notificar
    dia = hoy()
    for alerta in AlertaCorporativa.objects.filter(activa=True).prefetch_related('destinatarios'):
        n = alerta.valor_umbral
        avisos = []
        if alerta.condicion == 'FACTURA_VENCIDA_DIAS':
            for f in Factura.objects.filter(estado='VENCIDA', fecha_vencimiento__lt=dia - timedelta(days=int(n))).select_related('cliente'):
                avisos.append((f'{f.numero_completo} lleva más de {int(n)} días vencida', f.cliente.nombre, ('FACTURA', f.pk)))
        elif alerta.condicion == 'DEUDA_CLIENTE_SUPERIOR':
            for c in Cliente.objects.vigentes().filter(facturas__estado__in=['EMITIDA', 'VENCIDA']).distinct():
                if c.deuda > n:
                    avisos.append((f'{c.nombre} debe más de {n:.0f} €', '', ('CLIENTE', c.pk)))
        elif alerta.condicion == 'FALLOS_ENVIO':
            fallos = (Envio.objects.filter(estado='FALLIDO', factura__isnull=False).values('factura__cliente')
                      .annotate(n=Count('id')).filter(n__gte=int(n)))
            for fila in fallos:
                c = Cliente.objects.get(pk=fila['factura__cliente'])
                avisos.append((f'{c.nombre} acumula {fila["n"]} fallos de envío', '', ('CLIENTE', c.pk)))
        elif alerta.condicion == 'REVISION_SIN_RESOLVER_DIAS':
            from facturacion.models import SolicitudAprobacion
            for s in SolicitudAprobacion.objects.filter(tipo='CAMBIO_RANGO', estado='PENDIENTE',
                                                        fecha_solicitud__lt=timezone.now() - timedelta(days=int(n))):
                avisos.append((f'La revisión de {s.cliente} lleva más de {int(n)} días sin resolver', '', ('SOLICITUD_APROBACION', s.pk)))
        elif alerta.condicion == 'COBRO_SIN_CONCILIAR_DIAS':
            for c in Cobro.objects.filter(factura__isnull=True, fecha_cobro__lt=dia - timedelta(days=int(n))):
                avisos.append((f'Un cobro de {c.importe} € lleva más de {int(n)} días sin conciliar', '', ('COBRO', c.pk)))
        elif alerta.condicion == 'PROCESO_FALLIDO':
            for ej in EjecucionProceso.objects.filter(estado='FALLIDA', fecha_inicio__date=dia):
                avisos.append((f'Ha fallado {ej.get_tipo_proceso_display().lower()}', ej.detalle_errores[:120], ('PROCESO', ej.pk)))
        for mensaje, detalle, elemento in avisos[:20]:
            for u in alerta.destinatarios.filter(activo=True):
                # Una vez al día por elemento y destinatario
                if Notificacion.objects.filter(usuario=u, mensaje=mensaje[:255], fecha_creacion__date=dia).exists():
                    continue
                canales = alerta.canales or ['INTERNO']
                noti = None
                if 'INTERNO' in canales:
                    noti = notificar(u, mensaje, categoria='SISTEMA', prioridad='ALTA', detalle=f'Alerta «{alerta.nombre}» {detalle}'[:255],
                                     elemento=elemento)
                from nucleo.mensajeria import obtener_mensajeria
                if 'EMAIL' in canales:
                    obtener_mensajeria('EMAIL').enviar(u.correo_corporativo, f'[Alerta TurbineH] {mensaje}', detalle)
                if 'WHATSAPP' in canales and u.telefono:
                    obtener_mensajeria('WHATSAPP').enviar(u.telefono, '', mensaje)
                del noti


# ------------------------------------------------------------------ periodos contables (FR31)

def asegurar_periodos(meses=8):
    """Crea los periodos de los últimos meses y trimestres si no existen."""
    from nucleo.fechas import sumar_meses, trimestre, ultimo_dia
    base = primer_dia(hoy())
    for i in range(meses):
        m = sumar_meses(base, -i)
        PeriodoContable.objects.get_or_create(id_periodo=mes_clave(m), defaults={
            'tipo': 'MENSUAL', 'fecha_inicio': m, 'fecha_fin': ultimo_dia(m)})
        if m.month in (1, 4, 7, 10) and i:
            PeriodoContable.objects.get_or_create(id_periodo=f'{m.year}-T{trimestre(m)}', defaults={
                'tipo': 'TRIMESTRAL', 'fecha_inicio': m, 'fecha_fin': ultimo_dia(sumar_meses(m, 2))})


def resumen_periodo(p):
    from cobros.models import Cobro
    from facturacion.models import Factura
    facturas = Factura.objects.filter(fecha_emision__range=(p.fecha_inicio, p.fecha_fin), estado__in=Factura.ESTADOS_EMITIDOS)
    return {
        'facturado': facturas.aggregate(t=Sum('importe_total'))['t'] or 0,
        'cobrado': Cobro.objects.filter(fecha_cobro__range=(p.fecha_inicio, p.fecha_fin), factura__isnull=False).aggregate(t=Sum('importe'))['t'] or 0,
        'rectificativas': facturas.filter(tipo='RECTIFICATIVA').count(),
        'borradores': Factura.objects.filter(estado__in=['BORRADOR', 'PENDIENTE_APROBACION'], fecha__range=(p.fecha_inicio, p.fecha_fin)).count(),
        'sin_conciliar': Cobro.objects.filter(fecha_cobro__range=(p.fecha_inicio, p.fecha_fin)).filter(
            Q(factura__isnull=True) | Q(regla_conciliacion__endswith='importe distinto')).count(),
    }


def cerrar_periodo(p, usuario):
    if not usuario.es_admin:
        raise PermissionError('Solo administración puede cerrar periodos.')
    p.cerrado, p.fecha_cierre, p.cerrado_por = True, timezone.now(), usuario
    p.save()
    auditar(usuario, 'Cerrar periodo', p.nombre, 'Abierto', 'Cerrado')


def reabrir_periodo(p, usuario, motivo):
    """Reabrir requiere permiso de superadministrador y un motivo (FR31)."""
    if not usuario.es_superadmin:
        raise PermissionError('Solo un superadministrador puede reabrir un periodo.')
    if not motivo.strip():
        raise ValueError('Indica el motivo de la reapertura.')
    p.cerrado, p.motivo_reapertura = False, motivo
    p.save()
    auditar(usuario, 'Reabrir periodo', p.nombre, 'Cerrado', f'Abierto · {motivo}')
