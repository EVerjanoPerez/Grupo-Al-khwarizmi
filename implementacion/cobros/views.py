"""Pantallas 5.x: cobros, conciliación, incidencias, disputas y recordatorios (CU-11, CU-12, CU-19, CU-31)."""
import logging
from datetime import date, timedelta

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from clientes.models import clientes_visibles
from configuracion.servicios import auditar
from facturacion.models import Envio, Factura
from nucleo.dinero import a_decimal
from nucleo.fechas import hoy
from nucleo.permisos import cliente_o_404, factura_o_404, incidencia_o_404, requiere_admin
from usuarios.models import DocumentoAdjunto, Usuario

from . import servicios as srv
from .models import Cobro, Incidencia
from .pasarelas import obtener_pasarela

log = logging.getLogger('turbineh')


def _incidencias_visibles(u):
    qs = Incidencia.objects.select_related('cliente', 'factura', 'responsable')
    if not u.es_admin:
        qs = qs.filter(Q(cliente__in=clientes_visibles(u)) | Q(responsable=u)).distinct()
    return qs


# ------------------------------------------------------------------ 5.1 Cobros e incidencias
def panel(request):
    u = request.user
    cobros = srv.cobros_por_conciliar().select_related('factura', 'factura__cliente')
    if not u.es_admin:
        cobros = cobros.filter(factura__cliente__in=clientes_visibles(u))
    ver = request.GET.get('ver', 'abiertas')
    incidencias = _incidencias_visibles(u)
    incidencias = incidencias.filter(fecha_cierre__isnull=True) if ver == 'abiertas' else incidencias.filter(fecha_cierre__isnull=False)
    orden = {'ALTA': 0, 'MEDIA': 1, 'BAJA': 2}
    incidencias = sorted(incidencias[:100], key=lambda i: (orden[i.prioridad], -i.fecha_apertura.timestamp()))
    recientes = Cobro.objects.filter(factura__isnull=False).exclude(regla_conciliacion__endswith='importe distinto').select_related('factura__cliente')
    if not u.es_admin:
        recientes = recientes.filter(factura__cliente__in=clientes_visibles(u))
    return render(request, 'cobros/panel.html', {'cobros': cobros[:50], 'incidencias': incidencias, 'ver': ver,
                                                 'recientes': recientes.order_by('-fecha_conciliacion', '-fecha_cobro')[:15]})


@require_POST
@requiere_admin
def consultar(request):
    """Consulta la pasarela; en el entorno de pruebas genera pagos simulados (FR42)."""
    try:
        ej = srv.consultar_pasarelas(request.user, simular=int(request.POST.get('simular', 3)))
        messages.success(request, f'Consulta de cobros: {ej.resumen}.')
    except Exception as e:  # noqa: BLE001
        messages.error(request, f'No se ha podido consultar la pasarela: {e}')
    return redirect(request.POST.get('volver') or 'cobros:panel')


# ------------------------------------------------------------------ 5.2 Conciliar cobro
@requiere_admin
def conciliar(request, pk):
    cobro = get_object_or_404(Cobro, pk=pk)
    if request.method == 'POST':
        ids = request.POST.getlist('facturas')
        facturas = list(Factura.objects.filter(pk__in=ids, estado__in=Factura.ESTADOS_PENDIENTES))
        try:
            srv.conciliar(cobro, facturas, request.user, 'Conciliación manual')
            messages.success(request, 'Cobro conciliado.' + (' Las facturas quedan pagadas y se detienen sus recordatorios.'
                                                              if all(Factura.objects.get(pk=f.pk).estado == 'PAGADA' for f in facturas) else
                                                              ' La diferencia queda pendiente de revisión.'))
            return redirect('cobros:panel')
        except srv.CobroNoValido as e:
            messages.error(request, str(e))
    q = (request.GET.get('q') or '').strip()
    abiertas = srv.facturas_abiertas(cobro.moneda)
    if q:
        filtro = Q(cliente__razon_social__icontains=q) | Q(cliente__nombre_comercial__icontains=q)
        if q.rsplit('-', 1)[-1].isdigit():
            filtro |= Q(numero=int(q.rsplit('-', 1)[-1]))
        abiertas = abiertas.filter(filtro)
    pagador = srv._normalizar(cobro.pagador)

    def puntuacion(f):
        p = 0
        if f.pendiente == cobro.importe:
            p += 4
        if pagador and pagador[:6] in srv._normalizar(f.cliente.razon_social):
            p += 3
        if f.numero_completo in (cobro.concepto or '').upper():
            p += 5
        return -p, abs(f.pendiente - cobro.importe)
    candidatas = sorted(abiertas[:300], key=puntuacion)[:12]
    sugeridas = {f.pk for f in candidatas if puntuacion(f)[0] <= -4}
    return render(request, 'cobros/conciliar.html', {'cobro': cobro, 'candidatas': candidatas, 'sugeridas': sugeridas, 'q': q})


@require_POST
@requiere_admin
def deshacer(request, pk):
    cobro = get_object_or_404(Cobro, pk=pk)
    try:
        srv.deshacer_conciliacion(cobro, request.user, request.POST.get('motivo', ''))
        messages.success(request, 'Conciliación deshecha. El cobro vuelve a estar pendiente.')
    except srv.CobroNoValido as e:
        messages.error(request, str(e))
    return redirect(request.POST.get('volver') or 'cobros:panel')


# ------------------------------------------------------------------ 5.3 Registrar pago (CU-12)
def registrar(request):
    u = request.user
    abiertas = Factura.objects.filter(cliente__in=clientes_visibles(u), estado__in=Factura.ESTADOS_PENDIENTES,
                                      importe_total__gt=0).select_related('cliente').order_by('cliente__razon_social', 'fecha')
    factura = None
    if request.GET.get('factura') or request.POST.get('factura'):
        factura = factura_o_404(u, request.GET.get('factura') or request.POST.get('factura'))
    error = None
    if request.method == 'POST':
        try:
            if not factura:
                raise srv.CobroNoValido('Elige la factura.')
            fecha = date.fromisoformat(request.POST.get('fecha') or hoy().isoformat())
            srv.registrar_pago_manual(factura, u, fecha, a_decimal(request.POST.get('importe'), None), request.POST.get('medio', ''),
                                      request.FILES.get('justificante'))
            factura.refresh_from_db()
            messages.success(request, f'Pago registrado. {factura.numero_completo} está {factura.estado_visible.lower()}.')
            return redirect('facturacion:detalle', pk=factura.pk)
        except (srv.CobroNoValido, ValueError) as e:
            error = str(e)
    otras = abiertas.filter(cliente=factura.cliente).exclude(pk=factura.pk) if factura else []
    return render(request, 'cobros/registrar.html', {'abiertas': abiertas, 'f': factura, 'error': error, 'otras': otras, 'hoy': hoy(),
                                                     'medios': ['Transferencia', 'Tarjeta', 'Domiciliación', 'Efectivo', 'Otro']})


# ------------------------------------------------------------------ 5.4 Abrir incidencia / 5.6 Poner en disputa
def abrir_incidencia(request):
    u = request.user
    factura = factura_o_404(u, request.GET['factura']) if request.GET.get('factura') else None
    cliente = factura.cliente if factura else (cliente_o_404(u, request.GET['cliente']) if request.GET.get('cliente') else None)
    error = None
    if request.method == 'POST':
        try:
            factura = factura_o_404(u, request.POST['factura']) if request.POST.get('factura') else None
            cliente = factura.cliente if factura else cliente_o_404(u, request.POST.get('cliente'))
            responsable = Usuario.objects.get(pk=request.POST.get('responsable'), activo=True)
            disputa = bool(request.POST.get('disputa')) and factura is not None
            fecha_rev = date.fromisoformat(request.POST['fecha_revision']) if request.POST.get('fecha_revision') else None
            titulo = (request.POST.get('titulo') or '').strip() or 'Incidencia de facturación'
            descripcion = (request.POST.get('descripcion') or '').strip()
            if not descripcion:
                raise srv.CobroNoValido('Describe la incidencia.')
            if disputa and factura.disputa_abierta:
                raise srv.CobroNoValido('La factura ya está en disputa.')
            inc = srv.abrir_incidencia(u, titulo, descripcion, responsable, request.POST.get('prioridad', 'MEDIA'), cliente, factura,
                                       es_disputa=disputa, pausa_recordatorios=bool(request.POST.get('pausar')), fecha_revision=fecha_rev)
            messages.success(request, 'Incidencia abierta. Se ha avisado al responsable.')
            return redirect('cobros:incidencia', pk=inc.pk)
        except (srv.CobroNoValido, Usuario.DoesNotExist, ValueError, Http404) as e:
            error = str(e) or 'Revisa los datos.'
    visibles = clientes_visibles(u)
    return render(request, 'cobros/abrir_incidencia.html', {
        'f': factura, 'cliente': cliente, 'clientes': visibles.order_by('razon_social'), 'error': error,
        'facturas': Factura.objects.filter(cliente=cliente, numero__isnull=False).order_by('-fecha')[:50] if cliente else [],
        'usuarios': Usuario.objects.filter(activo=True), 'revision': hoy() + timedelta(days=7)})


def disputa(request, pk):
    f = factura_o_404(request.user, pk)
    error = None
    if request.method == 'POST':
        try:
            responsable = Usuario.objects.get(pk=request.POST.get('responsable'), activo=True)
            fecha_rev = date.fromisoformat(request.POST.get('fecha_revision'))
            motivo = (request.POST.get('motivo') or '').strip()
            if not motivo:
                raise srv.CobroNoValido('Indica el motivo de la disputa.')
            inc = srv.poner_en_disputa(f, request.user, motivo, fecha_rev, responsable)
            messages.success(request, 'Factura en disputa: no se enviarán recordatorios hasta la fecha de revisión.')
            return redirect('cobros:incidencia', pk=inc.pk)
        except (srv.CobroNoValido, Usuario.DoesNotExist, ValueError, TypeError) as e:
            error = str(e) or 'Revisa los datos.'
    historial = [(e.fecha_envio, e.get_tipo_display(), f'{e.get_canal_display().lower()} · {e.get_estado_display().lower()}') for e in f.envios.all()[:6]]
    return render(request, 'cobros/disputa.html', {'f': f, 'error': error, 'usuarios': Usuario.objects.filter(activo=True),
                                                   'revision': hoy() + timedelta(days=7), 'historial': historial})


# ------------------------------------------------------------------ 5.5 Detalle de incidencia
def incidencia(request, pk):
    inc = incidencia_o_404(request.user, pk)
    if request.method == 'POST':
        accion = request.POST.get('accion')
        try:
            if accion == 'cerrar':
                srv.cerrar_incidencia(inc, request.user, request.POST.get('resolucion', ''))
                messages.success(request, 'Incidencia cerrada.' + (' Se reanudan los recordatorios de la factura.' if inc.factura and inc.factura.estado in Factura.ESTADOS_PENDIENTES else ''))
                return redirect('cobros:panel')
            if accion == 'revision':
                inc.fecha_revision = date.fromisoformat(request.POST.get('fecha_revision'))
                inc.save(update_fields=['fecha_revision'])
                auditar(request.user, 'Cambiar revisión de incidencia', f'Incidencia {inc.pk}', '', f'{inc.fecha_revision:%d/%m/%Y}')
                messages.success(request, 'Fecha de revisión actualizada.')
        except (srv.CobroNoValido, ValueError, TypeError) as e:
            messages.error(request, str(e))
        return redirect('cobros:incidencia', pk=pk)
    comentarios = inc.comentarios.select_related('autor').order_by('fecha_creacion')
    if not request.user.es_admin:
        comentarios = comentarios.filter(restringido_solo_admin=False)
    return render(request, 'cobros/incidencia.html', {'inc': inc, 'comentarios': comentarios, 'adjuntos': inc.adjuntos.all(),
                                                      'tipos_adjunto': DocumentoAdjunto.TIPOS})


# ------------------------------------------------------------------ 5.7 Recordatorios programados
def recordatorios(request):
    u = request.user
    h = hoy()
    facturas = srv.facturas_abiertas().filter(cliente__in=clientes_visibles(u))
    dias = int(request.GET.get('dias', 14))
    previstos = srv.programados(h, h + timedelta(days=dias), facturas)
    enviados = Envio.objects.filter(tipo='RECORDATORIO', fecha_envio__date__gte=h - timedelta(days=3),
                                    factura__cliente__in=clientes_visibles(u)).select_related('factura__cliente')
    filas = [{'fecha': e.fecha_envio, 'factura': e.factura, 'etiqueta': e.etiqueta, 'canal': e.get_canal_display(),
              'estado': 'Enviado' if e.exitoso else 'Fallido', 'enviado': True} for e in enviados]
    filas += [{**p, 'enviado': False} for p in previstos if not (p['fecha'] == h and any(
        x['factura'].pk == p['factura'].pk and x['enviado'] for x in filas))]
    omitidos = sum(1 for p in previstos if p['estado'] == 'Omitido')
    return render(request, 'cobros/recordatorios.html', {'filas': filas, 'omitidos': omitidos, 'dias': dias})


# ------------------------------------------------------------------ webhook de la pasarela (FR42, FR42.1)
@csrf_exempt
@require_POST
def webhook(request, proveedor):
    proveedor = proveedor.upper()
    if proveedor not in ('STRIPE', 'REVOLUT'):
        raise Http404
    pasarela = obtener_pasarela(proveedor)
    firma = request.headers.get('X-Firma') or request.headers.get('Stripe-Signature', '')
    if not pasarela.verificar_firma_webhook(request.body, firma):
        log.warning('Webhook de %s con firma no válida', proveedor)
        return HttpResponseForbidden('Firma no válida')
    try:
        cobro = pasarela.cobro_desde_evento(request.body)
    except (ValueError, KeyError) as e:
        return HttpResponseBadRequest(f'Evento no válido: {e}')
    cobro, nuevo = srv.registrar_movimiento(cobro)
    return JsonResponse({'cobro': cobro.pk, 'nuevo': nuevo, 'conciliado': cobro.conciliado,
                         'factura': cobro.factura.numero_completo if cobro.factura else None})


__all__ = ['HttpResponse']
