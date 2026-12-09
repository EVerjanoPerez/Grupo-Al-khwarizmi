"""Pantallas 6.x: cuadro de mando, exportaciones y paquete para la gestoría (CU-09, FR52–FR54)."""
from django.contrib import messages
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from configuracion.models import PeriodoContable
from configuracion.procesos import asegurar_periodos
from configuracion.servicios import config
from nucleo.fechas import hoy, primer_dia, sumar_meses
from nucleo.permisos import requiere_admin

from . import servicios as srv
from .models import Informe


@requiere_admin
def panel(request):
    periodo = request.GET.get('periodo', 'mes')
    if periodo not in dict(srv.PERIODOS):
        periodo = 'mes'
    k = srv.kpis(request.user, periodo)
    desde, hasta = k['inicio'].isoformat(), k['fin'].isoformat()
    base = reverse('facturacion:lista')
    enlaces = {'facturado': f'{base}?desde={desde}&hasta={hasta}&estado=PENDIENTE&estado=VENCIDA&estado=PAGADA&estado=RECTIFICADA&estado=INCOBRABLE',
               'cobrado': f'{base}?desde={desde}&hasta={hasta}&estado=PAGADA', 'pendiente': f'{base}?estado=PENDIENTE&estado=VENCIDA',
               'vencido': f'{base}?estado=VENCIDA'}
    return render(request, 'informes/panel.html', {
        'k': k, 'periodo': periodo, 'periodos': srv.PERIODOS, 'serie': srv.serie_mensual(request.user), 'enlaces': enlaces,
        'prevision': srv.prevision(request.user), 'deudores': srv.mayores_deudores(request.user), 'moneda_base': config().moneda_base,
        'informes': srv.INFORMES, 'mios': Informe.objects.filter(usuario=request.user)[:8]})


@require_POST
@requiere_admin
def exportar(request):
    tipo = request.POST.get('informe') if request.POST.get('informe') in srv.INFORMES else 'facturas'
    formato = 'PDF' if request.POST.get('formato') == 'PDF' else 'CSV'
    filtros = {}
    if request.POST.get('periodo'):
        p = PeriodoContable.objects.filter(pk=request.POST['periodo']).first()
        if p:
            filtros = {'desde': p.fecha_inicio.isoformat(), 'hasta': p.fecha_fin.isoformat()}
    srv.crear_exportacion(request.user, tipo, formato, filtros)
    messages.success(request, 'Estamos generando el informe en segundo plano. Te avisaremos cuando esté listo.')
    return redirect('informes:panel')


@requiere_admin
def paquete(request):
    asegurar_periodos(14)
    periodos = PeriodoContable.objects.filter(fecha_fin__lt=hoy())
    if request.method == 'POST':
        p = periodos.filter(pk=request.POST.get('periodo')).first()
        contenido = request.POST.getlist('contenido')
        if not p or not contenido:
            messages.error(request, 'Elige el periodo y qué incluir en el paquete.')
        else:
            inf = srv.crear_paquete(request.user, p, contenido)
            messages.success(request, f'Generando {inf.nombre}. Te avisaremos cuando esté listo.')
            return redirect('informes:paquete')
    tipo = request.GET.get('tipo', 'MENSUAL')
    opciones = periodos.filter(tipo=tipo)
    sel = opciones.filter(pk=request.GET.get('periodo')).first() or opciones.first()
    return render(request, 'informes/paquete.html', {
        'tipo': tipo, 'opciones': opciones, 'sel': sel, 'resumen': srv.resumen_paquete(sel) if sel else None,
        'anteriores': Informe.objects.filter(tipo='PAQUETE_GESTORIA').select_related('usuario', 'periodo')[:12]})


__all__ = ['primer_dia', 'sumar_meses']
