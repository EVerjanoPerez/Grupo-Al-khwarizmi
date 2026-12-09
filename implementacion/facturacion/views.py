"""Pantallas 3.x (facturas y presupuestos) y 4.x (aprobaciones)."""
import json
from datetime import timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from clientes.models import clientes_visibles
from configuracion.models import Impuesto, Moneda
from configuracion.servicios import PeriodoCerrado, config
from informes.servicios import crear_exportacion, facturas_visibles, filtrar_facturas
from nucleo.dinero import a_decimal
from nucleo.fechas import hoy
from nucleo.permisos import cliente_o_404, factura_o_404, presupuesto_o_404
from usuarios.models import DocumentoAdjunto, Usuario

from . import aprobaciones as apr
from . import servicios as srv
from .estados import TransicionNoPermitida
from .models import Factura, Presupuesto, ProductoCatalogo, SolicitudAprobacion

ESTADOS_FILTRO = [('BORRADOR', 'Borrador'), ('PENDIENTE_APROBACION', 'Pendiente de aprobación'), ('PENDIENTE', 'Pendiente'),
                  ('VENCIDA', 'Vencida'), ('DISPUTA', 'En disputa'), ('PAGADA', 'Pagada'), ('RECTIFICADA', 'Rectificada'),
                  ('ANULADA', 'Anulada'), ('INCOBRABLE', 'Incobrable')]
ERRORES = (srv.OperacionNoPermitida, TransicionNoPermitida, PeriodoCerrado)


# ------------------------------------------------------------------ 3.1 / 3.9 / 3.10 Facturas
def lista(request):
    qs = filtrar_facturas(facturas_visibles(request.user), request.GET).order_by('-fecha', '-numero', '-id')
    pagina = Paginator(qs, 25).get_page(request.GET.get('pagina'))
    total = qs.aggregate(t=Sum('importe_total'))['t'] or 0
    filtros = sum(1 for k in ('estado', 'tipo', 'responsable', 'moneda', 'desde', 'hasta', 'pais', 'cliente') if request.GET.getlist(k))
    return render(request, 'facturacion/lista.html', {
        'pagina': pagina, 'total_filtrado': total, 'n_filtradas': qs.count(), 'filtros_activos': filtros,
        'estados': ESTADOS_FILTRO, 'tipos': Factura.Tipo.choices, 'sel_estados': request.GET.getlist('estado'),
        'sel_tipos': request.GET.getlist('tipo'), 'responsables': Usuario.objects.filter(activo=True),
        'monedas': Moneda.objects.filter(activa=True), 'mes': hoy()})


@require_POST
def exportar(request):
    formato = 'PDF' if request.POST.get('formato') == 'PDF' else 'CSV'
    filtros = {k: (request.POST.getlist(k) if k in ('estado', 'tipo') else request.POST.get(k))
               for k in ('q', 'estado', 'tipo', 'responsable', 'moneda', 'desde', 'hasta', 'pais', 'cliente') if request.POST.getlist(k) and any(request.POST.getlist(k))}
    inf = crear_exportacion(request.user, 'facturas', formato, filtros)
    messages.success(request, f'Estamos preparando la exportación ({formato}). Te avisaremos cuando esté lista en Notificaciones.'
                     if inf.estado != 'LISTO' else 'Exportación lista.')
    return redirect(request.POST.get('volver') or 'facturacion:lista')


# ------------------------------------------------------------------ 3.2 Nueva factura / edición de borradores
def _catalogo_json():
    return json.dumps([{'id': p.pk, 'nombre': p.nombre, 'precio': str(p.precio_unitario), 'impuesto': str(p.porcentaje_impuesto)}
                       for p in ProductoCatalogo.objects.filter(activo=True)])


def _contexto_editor(request, factura=None, cliente=None, lineas=None, errores=None):
    cfg = config()
    c = cliente or (factura.cliente if factura else None)
    return {
        'f': factura, 'cliente': c, 'clientes': clientes_visibles(request.user).filter(estado='ACTIVO').order_by('razon_social'),
        'impuestos': Impuesto.objects.filter(activo=True), 'productos': ProductoCatalogo.objects.filter(activo=True),
        'catalogo_json': _catalogo_json(), 'lineas': lineas if lineas is not None else (factura.lineas_ordenadas() if factura else []),
        'serie': cfg.serie('PUNTUAL'), 'umbral': cfg.umbral_aprobacion_inferior, 'errores': errores or [],
        'centros': Factura.objects.exclude(centro_coste='').values_list('centro_coste', flat=True).distinct()[:30],
        'fecha': (factura.fecha if factura else hoy()), 'vence': (factura.fecha_vencimiento if factura else hoy() + timedelta(days=cfg.plazo_pago_defecto)),
        'impuesto_defecto': cfg.impuesto_defecto, 'anomalia': srv.aviso_anomalia(factura) if factura else None,
        'motivos': srv.motivos_aprobacion(factura) if factura else [],
    }


def _datos_cabecera(post):
    from datetime import date
    datos = {'centro_coste': (post.get('centro_coste') or '')[:80], 'notas': post.get('notas', '')}
    for campo, clave in (('fecha', 'fecha'), ('fecha_vencimiento', 'vence')):
        try:
            datos[campo] = date.fromisoformat(post.get(clave))
        except (TypeError, ValueError):
            pass
    return datos


def nueva(request, pk=None):
    factura = factura_o_404(request.user, pk) if pk else None
    if factura and not factura.estado_actual.editable:
        messages.warning(request, 'Solo se pueden editar las facturas en borrador.')
        return redirect('facturacion:detalle', pk=factura.pk)
    cliente = None
    if request.GET.get('cliente'):
        cliente = cliente_o_404(request.user, request.GET['cliente'])
    if request.method == 'POST':
        cliente = cliente_o_404(request.user, request.POST.get('cliente')) if request.POST.get('cliente') else None
        lineas, errores = srv.leer_lineas(request.POST)
        datos = _datos_cabecera(request.POST)
        if not cliente:
            errores.insert(0, 'Elige el cliente.')
        if datos.get('fecha') and datos.get('fecha_vencimiento') and datos['fecha_vencimiento'] < datos['fecha']:
            errores.append('El vencimiento no puede ser anterior a la fecha de la factura.')
        if errores:
            return render(request, 'facturacion/editor.html', _contexto_editor(request, factura, cliente, _lineas_tmp(lineas), errores))
        if factura:
            factura.cliente = cliente
            srv.actualizar_borrador(factura, request.user, lineas, **datos)
        else:
            factura = srv.crear_borrador(cliente, request.user, lineas, **datos)
        accion = request.POST.get('accion')
        if accion == 'previa':
            return redirect('facturacion:pdf', pk=factura.pk)
        if accion == 'emitir':
            return _emitir(request, factura)
        messages.success(request, 'Borrador guardado. No consume número hasta que se emita.')
        return redirect('facturacion:editar', pk=factura.pk)
    return render(request, 'facturacion/editor.html', _contexto_editor(request, factura, cliente))


def _lineas_tmp(lineas):
    from .models import LineaFactura
    return [LineaFactura(**d) for d in lineas]


def _emitir(request, factura):
    try:
        r = srv.solicitar_emision(factura, request.user)
    except srv.DatosIncompletos as e:
        return render(request, 'facturacion/error_emitir.html', {'f': factura, 'faltan': e.faltan, 'c': factura.cliente})
    except ERRORES as e:
        messages.error(request, str(e))
        return redirect('facturacion:editar' if factura.estado_actual.editable else 'facturacion:detalle', pk=factura.pk)
    factura.refresh_from_db()
    if r == 'PENDIENTE':
        messages.info(request, 'La factura necesita aprobación. Te avisaremos cuando se resuelva.')
    else:
        envios = factura.envios.all()
        if envios and all(e.exitoso for e in envios):
            messages.success(request, f'Factura {factura.numero_completo} emitida y enviada a {", ".join(e.destinatario for e in envios)}.')
        else:
            messages.warning(request, f'Factura {factura.numero_completo} emitida, pero no se ha podido enviar. Revisa el contacto.')
    return redirect('facturacion:detalle', pk=factura.pk)


@require_POST
def emitir(request, pk):
    return _emitir(request, factura_o_404(request.user, pk))


@require_POST
def borrar(request, pk):
    f = factura_o_404(request.user, pk)
    try:
        srv.borrar_borrador(f, request.user)
        messages.success(request, 'Borrador eliminado.')
        return redirect('facturacion:lista')
    except ERRORES as e:
        messages.error(request, str(e))
        return redirect('facturacion:detalle', pk=pk)


# ------------------------------------------------------------------ 3.3 Detalle de factura
def detalle(request, pk):
    f = factura_o_404(request.user, pk)
    if f.estado_actual.editable and not request.GET.get('ver'):
        return redirect('facturacion:editar', pk=pk)
    historial = []
    for e in f.envios.select_related('envio_original'):
        titulo = {'FACTURA': 'Factura enviada', 'RECORDATORIO': f'Recordatorio · {e.etiqueta}'.strip(' ·')}.get(e.tipo, e.get_tipo_display())
        if e.envio_original_id:
            titulo += ' (reintento)'
        historial.append((e.fecha_envio, f'{titulo} por {e.get_canal_display().lower()}',
                          f'{e.destinatario} · {e.get_estado_display().lower()}{" · " + e.detalle_error if e.detalle_error else ""}', e.exitoso))
    for c in f.cobros.all():
        from django.utils import timezone
        from datetime import datetime, time
        historial.append((timezone.make_aware(datetime.combine(c.fecha_cobro, time(12))), f'Cobro {c.get_origen_display().lower()} de {c.importe} {c.moneda}',
                          c.regla_conciliacion or 'Pendiente de revisar', True))
    from configuracion.models import RegistroAuditoria
    for a in RegistroAuditoria.objects.filter(entidad_afectada=f'Factura {f.numero_completo}', tipo_operacion='Cambio de estado de factura'):
        historial.append((a.fecha_hora, f'Estado: {a.valor_nuevo}', f'antes {a.valor_anterior.lower()} · {a.usuario or "sistema"}', True))
    historial.sort(key=lambda x: x[0], reverse=True)
    comentarios = f.comentarios.select_related('autor')
    if not request.user.es_admin:
        comentarios = comentarios.filter(restringido_solo_admin=False)
    return render(request, 'facturacion/detalle.html', {
        'f': f, 'lineas': f.lineas_ordenadas(), 't': f.totales(), 'historial': historial, 'comentarios': comentarios,
        'adjuntos': f.adjuntos.all(), 'tipos_adjunto': DocumentoAdjunto.TIPOS, 'solicitudes': f.solicitudes.select_related('aprobador'),
        'disputa': f.disputa_abierta, 'rectificativas': f.rectificativas.all(), 'cobros': f.cobros.all(),
        'usuarios': Usuario.objects.filter(activo=True)})


@require_POST
def reenviar(request, pk):
    f = factura_o_404(request.user, pk)
    try:
        envios = srv.enviar_factura(f, request.user, reintento=True)
        if envios and all(e.exitoso for e in envios):
            messages.success(request, 'Factura reenviada. El envío queda registrado como reintento; no se duplica la factura.')
        else:
            messages.warning(request, 'No se ha podido reenviar. Revisa los contactos de facturación.')
    except ERRORES as e:
        messages.error(request, str(e))
    return redirect('facturacion:detalle', pk=pk)


# ------------------------------------------------------------------ 3.4 Vista previa del PDF
def pdf(request, pk):
    f = factura_o_404(request.user, pk)
    datos = srv.leer_pdf(f)
    return render(request, 'facturacion/pdf.html', {'f': f, 'tamano': len(datos), 'es_presupuesto': False})


# ------------------------------------------------------------------ 3.7 Rectificar / 3.8 Anular o incobrable
def rectificar(request, pk):
    f = factura_o_404(request.user, pk)
    if not request.user.es_admin:
        messages.error(request, 'Solo administración puede rectificar facturas.')
        return redirect('facturacion:detalle', pk=pk)
    if not f.estado_actual.rectificable:
        messages.warning(request, 'Esta factura no se puede rectificar en su estado actual.')
        return redirect('facturacion:detalle', pk=pk)
    error = None
    if request.method == 'POST' and request.POST.get('crear'):
        try:
            rect = srv.crear_rectificativa(f, request.user, request.POST.get('importe_correcto'), request.POST.get('concepto', ''),
                                           request.POST.get('motivo', '').strip() or 'Sin motivo')
            messages.success(request, 'Rectificativa creada y enviada a aprobación.')
            return redirect('facturacion:detalle', pk=rect.pk)
        except ERRORES as e:
            error = str(e)
    importe = a_decimal(request.POST.get('importe_correcto'), None) if request.method == 'POST' else None
    historial = [(e.fecha_envio, f'Enviada por {e.get_canal_display().lower()}', e.destinatario) for e in f.envios.all()[:5]]
    return render(request, 'facturacion/rectificar.html', {'f': f, 'error': error, 'serie': config().serie('RECTIFICATIVA'),
                                                           'diferencia': (importe - f.importe_total) if importe is not None else None,
                                                           'historial': historial, 'incidencias': f.incidencias.all()})


def anular(request, pk):
    f = factura_o_404(request.user, pk)
    error = None
    if request.method == 'POST':
        try:
            srv.solicitar_cierre_deuda(f, request.user, request.POST.get('accion'), request.POST.get('motivo', ''))
            messages.success(request, 'Solicitud enviada a aprobación.')
            return redirect('facturacion:detalle', pk=pk)
        except ERRORES as e:
            error = str(e)
    from cobros.servicios import calendario_factura
    proximos = [r for r in calendario_factura(f) if r[0] >= hoy()][:4] if f.estado in Factura.ESTADOS_PENDIENTES else []
    return render(request, 'facturacion/anular.html', {'f': f, 'error': error, 'proximos': proximos})


# ------------------------------------------------------------------ 3.5 / 3.6 / 3.11 Presupuestos
def presupuestos(request):
    qs = Presupuesto.objects.filter(cliente__in=clientes_visibles(request.user)).select_related('cliente')
    if request.GET.get('q'):
        qs = qs.filter(cliente__razon_social__icontains=request.GET['q'])
    if request.GET.get('estado'):
        qs = qs.filter(estado=request.GET['estado'])
    pagina = Paginator(qs, 25).get_page(request.GET.get('pagina'))
    return render(request, 'facturacion/presupuestos.html', {
        'pagina': pagina, 'abiertos': qs.filter(estado__in=['PENDIENTE', 'ENVIADO']).count(), 'estados': Presupuesto.Estado.choices})


def nuevo_presupuesto(request):
    cliente = cliente_o_404(request.user, request.GET['cliente']) if request.GET.get('cliente') else None
    if request.method == 'POST':
        cliente = cliente_o_404(request.user, request.POST.get('cliente')) if request.POST.get('cliente') else None
        lineas, errores = srv.leer_lineas(request.POST)
        if not cliente:
            errores.insert(0, 'Elige el cliente.')
        if not errores:
            from datetime import date
            try:
                valido = date.fromisoformat(request.POST.get('valido_hasta'))
            except (TypeError, ValueError):
                valido = None
            p = srv.crear_presupuesto(cliente, request.user, lineas, valido, request.POST.get('notas', ''))
            if request.POST.get('accion') == 'enviar':
                try:
                    srv.enviar_presupuesto(p, request.user)
                    messages.success(request, f'Presupuesto {p.numero_completo} enviado al cliente.')
                except srv.OperacionNoPermitida as e:
                    messages.warning(request, f'Presupuesto guardado, pero no se ha enviado: {e}')
            else:
                messages.success(request, f'Presupuesto {p.numero_completo} guardado.')
            return redirect('facturacion:presupuesto', pk=p.pk)
        ctx = _contexto_editor(request, None, cliente, _lineas_tmp(lineas), errores)
    else:
        ctx = _contexto_editor(request, None, cliente)
    ctx.update({'es_presupuesto': True, 'vence': hoy() + timedelta(days=30), 'serie': config().serie('PRESUPUESTO')})
    return render(request, 'facturacion/editor.html', ctx)


def presupuesto(request, pk):
    p = presupuesto_o_404(request.user, pk)
    if request.method == 'POST':
        accion = request.POST.get('accion')
        try:
            if accion == 'enviar':
                srv.enviar_presupuesto(p, request.user)
                messages.success(request, 'Presupuesto enviado al cliente.')
            elif accion in ('aceptar', 'rechazar'):
                srv.responder_presupuesto(p, request.user, accion == 'aceptar', request.FILES.get('evidencia'))
                messages.success(request, f'Presupuesto marcado como {p.get_estado_display().lower()}.')
            elif accion == 'evidencia' and request.FILES.get('evidencia'):
                p.evidencia.save(request.FILES['evidencia'].name, request.FILES['evidencia'])
                messages.success(request, 'Evidencia adjuntada.')
            elif accion == 'convertir':
                f = srv.convertir_en_factura(p, request.user)
                messages.success(request, 'Se ha creado la factura en borrador con las líneas del presupuesto.')
                return redirect('facturacion:editar', pk=f.pk)
        except ERRORES as e:
            messages.error(request, str(e))
        return redirect('facturacion:presupuesto', pk=pk)
    return render(request, 'facturacion/presupuesto.html', {'p': p, 'lineas': p.lineas_ordenadas(), 't': p.totales(),
                                                            'envios': p.envios.all()})


def pdf_presupuesto(request, pk):
    p = presupuesto_o_404(request.user, pk)
    return render(request, 'facturacion/pdf.html', {'f': p, 'es_presupuesto': True, 'tamano': None})


# ------------------------------------------------------------------ 4.1 / 4.2 / 4.3 Aprobaciones (CU-27)
def aprobaciones(request):
    u = request.user
    pendientes = list(apr.pendientes_para(u))
    if u.es_admin:
        otras = list(apr.visibles(u).filter(estado='PENDIENTE').exclude(pk__in=[p.pk for p in pendientes]))
    else:
        otras = []
    sel_id = request.GET.get('id')
    sel = None
    if sel_id:
        sel = apr.visibles(u).filter(pk=sel_id).first()
    if sel is None and pendientes:
        sel = next((s for s in pendientes if apr.puede_aprobar(u, s)[0]), pendientes[0])
    puede, motivo = apr.puede_aprobar(u, sel) if sel else (False, '')
    return render(request, 'facturacion/aprobaciones.html', {
        'pendientes': pendientes, 'otras': otras, 'sel': sel, 'puede': puede, 'motivo_no': motivo,
        'suplentes': Usuario.objects.filter(activo=True, rol__in=['ADMIN', 'SUPERADMIN']).exclude(pk=u.pk),
        'n_resueltas': apr.visibles(u).exclude(estado='PENDIENTE').count()})


@require_POST
def resolver(request, pk):
    s = get_object_or_404(apr.visibles(request.user), pk=pk)
    aprobar = request.POST.get('decision') == 'aprobar'
    try:
        apr.resolver(s, request.user, aprobar, request.POST.get('comentario', ''))
        messages.success(request, f'Solicitud {s.codigo} {"aprobada" if aprobar else "rechazada"}.')
    except (apr.AprobacionNoPermitida, *ERRORES, srv.DatosIncompletos) as e:
        messages.error(request, str(e))
        return redirect(reverse('facturacion:aprobaciones') + f'?id={pk}')
    return redirect('facturacion:aprobaciones')


@require_POST
def suplente(request, pk):
    s = get_object_or_404(SolicitudAprobacion, pk=pk)
    nuevo = Usuario.objects.filter(pk=request.POST.get('suplente')).first()
    try:
        apr.reasignar(s, request.user, nuevo, request.POST.get('nota', ''))
        messages.success(request, f'Solicitud pasada a {nuevo}.')
    except (apr.AprobacionNoPermitida, AttributeError) as e:
        messages.error(request, str(e) if not isinstance(e, AttributeError) else 'Elige un suplente.')
    return redirect('facturacion:aprobaciones')


def resueltas(request):
    qs = apr.visibles(request.user).exclude(estado='PENDIENTE').order_by('-fecha_resolucion')
    pagina = Paginator(qs, 25).get_page(request.GET.get('pagina'))
    return render(request, 'facturacion/resueltas.html', {'pagina': pagina, 'n_pendientes': apr.pendientes_para(request.user).count()})
