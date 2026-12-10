"""Pantallas 2.x: clientes, fichas, suscripciones, importación y revisión de rango."""
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from configuracion.models import RegistroAuditoria, TarifaRango
from configuracion.servicios import config
from facturacion.models import Factura
from nucleo.dinero import formato_importe
from nucleo.fechas import hoy, primer_dia, sumar_meses, ultimo_dia
from nucleo.permisos import cliente_o_404, requiere_admin
from usuarios.models import DocumentoAdjunto, Usuario

from . import servicios as srv
from .forms import (BajaForm, ClienteForm, ContactoAltaForm, ContactoForm, ExcepcionForm, PausaForm, RecurrenteForm,
                    RevisionForm)
from .models import SECTORES, Cliente, ClienteEtiqueta, ContactoCliente, Favorito, Suscripcion, clientes_visibles

ESTADOS_FILTRO = [('ACTIVA', 'Activa'), ('PAUSADA', 'Pausada'), ('PROGRAMADA', 'Programada'), ('BAJA', 'Baja solicitada o inactivo'),
                  ('SIN', 'Sin suscripción')]


def _recordar_reciente(request, cliente):
    rec = [pk for pk in request.session.get('recientes', []) if pk != cliente.pk]
    request.session['recientes'] = [cliente.pk] + rec[:9]


def _filtrar(request, qs):
    g = request.GET
    if g.get('q'):
        q = g['q'].strip()
        contactos = ContactoCliente.objects.filter(Q(nombre__icontains=q) | Q(email__icontains=q)).values_list('cliente_id', flat=True)
        qs = qs.filter(Q(razon_social__icontains=q) | Q(nombre_comercial__icontains=q) | Q(nif__icontains=q) | Q(pk__in=list(contactos)))
    vista = g.get('vista', 'todos')
    if vista == 'favoritos':
        qs = qs.filter(favoritos__usuario=request.user)
    elif vista == 'recientes':
        qs = qs.filter(pk__in=request.session.get('recientes', []))
    if g.getlist('sector'):
        qs = qs.filter(sector__in=g.getlist('sector'))
    if g.get('ciudad'):
        qs = qs.filter(ciudad__icontains=g['ciudad'])
    if g.get('pais'):
        qs = qs.filter(pais=g['pais'])
    if g.get('responsable') == 'ninguno':
        qs = qs.filter(responsable__isnull=True)
    elif g.get('responsable'):
        qs = qs.filter(responsable_id=g['responsable'])
    if g.get('etiqueta'):
        qs = qs.filter(etiquetas__etiqueta=g['etiqueta'])
    estados = g.getlist('estado')
    if estados:
        f = Q()
        if 'ACTIVA' in estados:
            f |= Q(suscripciones__estado='ACTIVA', suscripciones__fecha_fin__isnull=True, estado='ACTIVO')
        if 'PAUSADA' in estados:
            f |= Q(suscripciones__estado='PAUSADA')
        if 'PROGRAMADA' in estados:
            f |= Q(suscripciones__estado='PROGRAMADA')
        if 'BAJA' in estados:
            f |= Q(estado='BAJA') | Q(suscripciones__fecha_fin__isnull=False, suscripciones__estado='ACTIVA')
        if 'SIN' in estados:
            f |= Q(suscripciones__isnull=True)
        qs = qs.filter(f)
    return qs.distinct()


# ------------------------------------------------------------------ 2.1 / 2.5 / 2.6 Lista de clientes
def lista(request):
    base = clientes_visibles(request.user)
    qs = _filtrar(request, base).select_related('responsable').prefetch_related('suscripciones', 'etiquetas')
    pagina = Paginator(qs.order_by('razon_social'), 25).get_page(request.GET.get('pagina'))
    filtros_activos = sum(1 for k in ('sector', 'estado', 'responsable', 'etiqueta', 'ciudad', 'pais') if request.GET.getlist(k))
    return render(request, 'clientes/lista.html', {
        'pagina': pagina, 'total': base.count(), 'mios': base.filter(responsable=request.user).count(),
        'vista': request.GET.get('vista', 'todos'), 'sectores': SECTORES, 'estados': ESTADOS_FILTRO, 'filtros_activos': filtros_activos,
        'responsables': Usuario.objects.filter(activo=True),
        'etiquetas': ClienteEtiqueta.objects.values_list('etiqueta', flat=True).distinct().order_by('etiqueta'),
        'seleccionando': request.GET.get('seleccionar') == '1',
        'sel_sectores': request.GET.getlist('sector'), 'sel_estados': request.GET.getlist('estado')})


def _ejecutar_confirmada(comando):
    """La pantalla ya mostró cuántos clientes se ven afectados y el envío del formulario es la
    confirmación del usuario (CU-33)."""
    from informes.comandos import AccionMasiva
    accion = AccionMasiva(comando)
    accion.confirmar()
    return accion.ejecutar_comando()


@require_POST
def masivas(request):
    """Acciones masivas con el patrón Command (CU-33, FR51)."""
    from informes.comandos import CambiarSectorCommand, ExportarSeleccionCommand, InformeSeleccionCommand
    ids = [int(i) for i in (request.POST.get('ids') or '').split(',') if i.isdigit()]
    clientes = list(clientes_visibles(request.user).filter(pk__in=ids))
    accion = request.POST.get('accion')
    if not clientes:
        messages.warning(request, 'No has seleccionado ningún cliente.')
        return redirect('clientes:lista')
    if accion == 'reasignar':
        if not request.user.es_admin:
            raise PermissionDenied
        return redirect(reverse('clientes:asignar') + '?ids=' + ','.join(str(c.pk) for c in clientes))
    if accion == 'sector':
        if not request.user.es_admin:
            raise PermissionDenied
        r = _ejecutar_confirmada(CambiarSectorCommand(clientes, request.user, request.POST.get('sector', '')))
        if r.errores:
            messages.warning(request, f'{r.exitos} de {r.total} clientes actualizados. Errores: ' + '; '.join(r.errores))
        else:
            messages.success(request, f'Sector cambiado en {r.exitos} cliente{"s" if r.exitos != 1 else ""}.')
        return redirect('clientes:lista')
    comando = ExportarSeleccionCommand(clientes, request.user) if accion == 'exportar' else InformeSeleccionCommand(clientes, request.user)
    r = _ejecutar_confirmada(comando)
    respuesta = HttpResponse(r.archivo, content_type='text/csv; charset=utf-8')
    respuesta['Content-Disposition'] = f'attachment; filename="{r.nombre_archivo}"'
    return respuesta


# ------------------------------------------------------------------ 2.3 Alta de cliente (CU-36)
@requiere_admin
def alta(request):
    form = ClienteForm(request.POST or None, usuario=request.user, initial={'pais': 'ES', 'moneda': config().moneda_base,
                                                                          'responsable': request.user})
    contacto = ContactoAltaForm(request.POST or None, prefix='contacto')
    duplicados = []
    if request.method == 'POST' and form.is_valid() and contacto.is_valid():
        duplicados = list(srv.posibles_duplicados(form.cleaned_data['nif']))
        motivo = form.cleaned_data.get('motivo_nif_repetido', '').strip()
        reactivar = request.POST.get('reactivar')
        if reactivar:
            c = Cliente.objects.get(pk=reactivar)
            srv.reactivar_cliente(c, request.user)
            messages.success(request, f'Se ha reactivado la ficha histórica de {c.nombre} en lugar de crear un duplicado.')
            return redirect('clientes:recurrente', pk=c.pk)
        if duplicados and not motivo:
            form.add_error('motivo_nif_repetido', 'Ya hay un cliente con este NIF. Reactiva su ficha o explica por qué lo repites.')
        else:
            datos = {k: v for k, v in form.cleaned_data.items() if k not in ('etiquetas',)}
            datos['motivo_nif_repetido'] = motivo
            c = srv.crear_cliente(datos, contacto.cleaned_data if contacto.cleaned_data.get('nombre') else None,
                                  form.cleaned_data.get('etiquetas'), request.user)
            messages.success(request, f'Cliente {c.nombre} dado de alta. Ahora activa su facturación recurrente.')
            return redirect('clientes:recurrente', pk=c.pk)
    elif request.method == 'POST' and form.data.get('nif'):
        duplicados = list(srv.posibles_duplicados(form.data.get('nif')))
    return render(request, 'clientes/alta.html', {'form': form, 'contacto': contacto, 'duplicados': duplicados})


# ------------------------------------------------------------------ 2.4 Importar clientes (CU-18)
@requiere_admin
def importar(request):
    carpeta = settings.VAR_DIR / 'tmp'
    carpeta.mkdir(exist_ok=True)
    clave = request.GET.get('fichero') or request.POST.get('fichero')
    if request.method == 'POST' and request.FILES.get('csv'):
        f = request.FILES['csv']
        if not f.name.lower().endswith('.csv') or f.size > settings.ADJUNTOS_TAMANO_MAX:
            messages.error(request, 'Sube un fichero CSV de 10 MB como máximo.')
            return redirect('clientes:importar')
        clave = secrets.token_hex(8)
        (carpeta / f'{clave}.csv').write_bytes(f.read())
        request.session[f'importacion_{clave}'] = f.name
        return redirect(reverse('clientes:importar') + f'?fichero={clave}')
    if not clave or not (carpeta / f'{clave}.csv').exists() or f'importacion_{clave}' not in request.session:
        return render(request, 'clientes/importar.html', {'paso': 1})
    nombre = request.session[f'importacion_{clave}']
    try:
        cabeceras, filas = srv.leer_csv((carpeta / f'{clave}.csv').read_bytes())
    except srv.OperacionCliente as e:
        messages.error(request, str(e))
        return redirect('clientes:importar')
    mapeo = [request.POST.get(f'col_{i}', p) if request.method == 'POST' else p for i, p in enumerate(srv.proponer_mapeo(cabeceras))]
    validas, errores = srv.validar_importacion(cabeceras, filas, mapeo)
    if request.method == 'POST' and request.POST.get('confirmar'):
        r = srv.importar(validas, errores, request.user, nombre)
        (carpeta / f'{clave}.csv').unlink(missing_ok=True)
        request.session.pop(f'importacion_{clave}', None)
        messages.success(request, f'Importación terminada: {r["creados"]} clientes creados, {r["rechazados"]} rechazados.')
        return redirect('clientes:lista')
    return render(request, 'clientes/importar.html', {
        'paso': 2, 'fichero': clave, 'nombre': nombre, 'n_filas': len(filas), 'columnas': list(zip(range(len(cabeceras)), cabeceras, mapeo)),
        'campos': srv.CAMPOS_IMPORTACION, 'validas': validas, 'errores': errores,
        'n_duplicados': sum(1 for e in errores if e[2] == 'Duplicado')})


# ------------------------------------------------------------------ ficha del cliente (2.2, 2.7, 2.8, 2.9)
def _contexto_ficha(request, c, pestana):
    _recordar_reciente(request, c)
    return {'c': c, 'pestana': pestana, 's': c.suscripcion, 'favorito': Favorito.objects.filter(usuario=request.user, cliente=c).exists()}


def ficha(request, pk):
    c = cliente_o_404(request.user, pk, incluir_eliminados=True)
    ctx = _contexto_ficha(request, c, 'resumen')
    pendientes = c.facturas.filter(estado__in=Factura.ESTADOS_PENDIENTES, importe_total__gt=0).order_by('fecha_vencimiento')
    ctx.update({
        'pendientes': pendientes, 'saldo': c.saldo(),
        'ultimas': c.facturas.filter(numero__isnull=False).exclude(estado__in=Factura.ESTADOS_PENDIENTES).order_by('-fecha', '-numero')[:4],
        'contacto': c.contacto_principal, 'comentarios': _comentarios(request.user, c)[:4],
        'excepciones': [e for e in (ctx['s'].excepciones.all() if ctx['s'] else []) if e.fecha_fin >= hoy()],
        'proxima': _proxima_factura(ctx['s']), 'solicitud_baja': ctx['s'] and ctx['s'].fecha_fin,
    })
    return render(request, 'clientes/ficha_resumen.html', ctx)


def _proxima_factura(s):
    if not s or s.estado in ('CANCELADA',):
        return None
    base = max(sumar_meses(primer_dia(hoy()), 1), primer_dia(s.fecha_inicio))
    if s.estado == 'PAUSADA':
        if not s.fecha_reactivacion_prevista:
            return None
        base = max(base, primer_dia(s.fecha_reactivacion_prevista))
        if s.fecha_reactivacion_prevista.day != 1:
            base = sumar_meses(base, 1)
    if s.fecha_fin and base > s.fecha_fin:
        return None
    return base


def _comentarios(usuario, cliente):
    qs = cliente.comentarios.select_related('autor')
    return qs if usuario.es_admin else qs.filter(restringido_solo_admin=False)


def ficha_facturas(request, pk):
    c = cliente_o_404(request.user, pk, incluir_eliminados=True)
    ctx = _contexto_ficha(request, c, 'facturas')
    facturas = c.facturas.order_by('-fecha', '-numero', '-id')
    ctx.update({'pagina': Paginator(facturas, 25).get_page(request.GET.get('pagina')), 'saldo': c.saldo(),
                'presupuestos': c.presupuestos.order_by('-fecha_creacion')[:10]})
    return render(request, 'clientes/ficha_facturas.html', ctx)


def ficha_contactos(request, pk):
    c = cliente_o_404(request.user, pk, incluir_eliminados=True)
    ctx = _contexto_ficha(request, c, 'contactos')
    ctx['contactos'] = c.contactos.order_by('-activo', 'funcion', 'nombre')
    return render(request, 'clientes/ficha_contactos.html', ctx)


def ficha_actividad(request, pk):
    c = cliente_o_404(request.user, pk, incluir_eliminados=True)
    ctx = _contexto_ficha(request, c, 'actividad')
    ctx.update({'eventos': linea_temporal(c), 'comentarios': _comentarios(request.user, c),
                'adjuntos': c.adjuntos.select_related('usuario'), 'tipos_adjunto': DocumentoAdjunto.TIPOS})
    return render(request, 'clientes/ficha_actividad.html', ctx)


def linea_temporal(c):
    """Eventos de negocio del cliente (FR10)."""
    from cobros.models import Cobro
    from facturacion.models import Envio
    ev = [(c.fecha_alta.date(), 'Alta de cliente', f'por {c.creado_por}' if c.creado_por else '')]
    for s in c.suscripciones.all():
        ev.append((s.fecha_inicio, 'Suscripción activada' if s.estado != 'PROGRAMADA' else 'Suscripción programada',
                   f'Plan {s.plan} · {formato_importe(s.cuota_mensual)}'))
        if s.fecha_inicio_pausa:
            ev.append((s.fecha_inicio_pausa, 'Suscripción pausada', s.motivo_pausa))
        if s.fecha_fin:
            ev.append((s.fecha_fin, 'Baja efectiva' if s.estado == 'CANCELADA' else 'Baja solicitada', s.motivo_baja))
    for f in c.facturas.filter(numero__isnull=False):
        ev.append((f.fecha_emision, 'Factura emitida', f'{f.numero_completo} · {formato_importe(f.importe_total, f.moneda)}'))
    for e in Envio.objects.filter(factura__cliente=c, tipo='RECORDATORIO').select_related('factura')[:30]:
        ev.append((e.fecha_envio.date(), 'Recordatorio enviado' if e.exitoso else 'Recordatorio fallido',
                   f'{e.factura.numero_completo} · {e.get_canal_display().lower()}'))
    for e in Envio.objects.filter(factura__cliente=c, tipo='FACTURA', exitoso=False).select_related('factura'):
        ev.append((e.fecha_envio.date(), 'Envío fallido', f'{e.factura.numero_completo} · {e.detalle_error}'))
    for co in Cobro.objects.filter(factura__cliente=c).select_related('factura'):
        ev.append((co.fecha_cobro, f'Pago recibido{" por " + co.get_origen_display() if co.origen != "MANUAL" else ""}',
                   f'{co.factura.numero_completo} · {formato_importe(co.importe, co.moneda)}'))
    for p in c.presupuestos.filter(fecha_envio__isnull=False):
        ev.append((p.fecha_envio, 'Presupuesto enviado', f'{p.numero_completo} · {formato_importe(p.total, p.moneda)}'))
    for i in c.incidencias.all():
        ev.append((i.fecha_apertura.date(), 'Disputa abierta' if i.es_disputa else 'Incidencia abierta', i.titulo))
    for r in c.revisiones.all():
        ev.append((r.fecha_revision, 'Revisión de rango', f'{r.tarifa_rango_anterior} → {r.tarifa_rango_nueva} · {r.fuente_dato}'))
    for a in RegistroAuditoria.objects.filter(tipo_operacion__in=['Asignar cliente', 'Reactivar cliente', 'Cambiar datos fiscales'],
                                              entidad_afectada__startswith=c.nombre).select_related('usuario')[:20]:
        ev.append((a.fecha_hora.date(), a.tipo_operacion.replace('Asignar cliente', 'Cambio de responsable'),
                   f'{a.valor_anterior} → {a.valor_nuevo}'))
    ev = [e for e in ev if e[0]]
    return sorted(ev, key=lambda e: e[0], reverse=True)[:60]


@require_POST
def favorito(request, pk):
    c = cliente_o_404(request.user, pk)
    fav, creado = Favorito.objects.get_or_create(usuario=request.user, cliente=c)
    if not creado:
        fav.delete()
    return redirect(request.POST.get('volver') or reverse('clientes:ficha', args=[pk]))


# ------------------------------------------------------------------ 2.10 Editar cliente / 2.16 Eliminar
def editar(request, pk):
    c = cliente_o_404(request.user, pk)
    form = ClienteForm(request.POST or None, instance=c, usuario=request.user)
    if request.method == 'POST' and form.is_valid():
        datos = {k: v for k, v in form.cleaned_data.items() if k in form.Meta.fields and k not in ('tarifa_rango',)
                 and not form.fields[k].disabled}
        c = Cliente.objects.get(pk=pk)
        cambios = srv.actualizar_cliente(c, datos, form.cleaned_data.get('etiquetas'), request.user)
        messages.success(request, f'Cambios guardados ({len(cambios)} campo{"s" if len(cambios) != 1 else ""}).')
        return redirect('clientes:ficha', pk=pk)
    s = c.suscripcion
    return render(request, 'clientes/editar.html', {'c': c, 'form': form, 'suscripcion_viva': s and s.estado != 'CANCELADA' and not s.fecha_fin,
                                                    'n_facturas': c.facturas.filter(numero__isnull=False).count()})


@require_POST
@requiere_admin
def eliminar(request, pk):
    c = cliente_o_404(request.user, pk)
    try:
        srv.eliminar_cliente(c, request.user, request.POST.get('motivo', ''))
    except srv.OperacionCliente as e:
        messages.error(request, str(e))
        return redirect('clientes:editar', pk=pk)
    messages.success(request, f'{c.nombre} ya no aparece en los listados. Sus datos y facturas se conservan.')
    return redirect('clientes:lista')


@require_POST
@requiere_admin
def reactivar_cliente(request, pk):
    c = cliente_o_404(request.user, pk, incluir_eliminados=True)
    try:
        srv.reactivar_cliente(c, request.user)
        messages.success(request, f'Se ha reactivado la ficha de {c.nombre}.')
    except srv.OperacionCliente as e:
        messages.error(request, str(e))
    return redirect('clientes:ficha', pk=pk)


# ------------------------------------------------------------------ contactos
def contacto(request, pk, contacto_pk=None):
    c = cliente_o_404(request.user, pk)
    obj = c.contactos.filter(pk=contacto_pk).first() if contacto_pk else None
    form = ContactoForm(request.POST or None, instance=obj)
    if request.method == 'POST' and form.is_valid():
        try:
            srv.guardar_contacto(c, obj, form.cleaned_data, request.user)
            messages.success(request, 'Contacto guardado.')
            return redirect('clientes:contactos', pk=pk)
        except srv.OperacionCliente as e:
            form.add_error(None, str(e))
    return render(request, 'clientes/contacto.html', {'c': c, 'form': form, 'obj': obj})


# ------------------------------------------------------------------ 2.11 Pausar suscripción (CU-25)
def pausar(request, pk):
    c = cliente_o_404(request.user, pk)
    s = c.suscripcion
    if not s or s.estado != 'ACTIVA':
        messages.warning(request, 'El cliente no tiene una suscripción activa que pausar.')
        return redirect('clientes:ficha', pk=pk)
    form = PausaForm(request.POST or None, initial={'desde': sumar_meses(primer_dia(hoy()), 1)})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            srv.pausar(s, request.user, d['desde'], d.get('reactivar'), d['motivo'], int(d['aviso']))
            messages.success(request, 'Suscripción pausada. No se generarán mensualidades durante la pausa.')
            return redirect('clientes:ficha', pk=pk)
        except srv.OperacionCliente as e:
            form.add_error(None, str(e))
    desde = form.data.get('desde') if form.is_bound else form.initial['desde']
    meses = []
    try:
        from datetime import date
        d0 = date.fromisoformat(str(desde)) if desde else sumar_meses(primer_dia(hoy()), 1)
        hasta = date.fromisoformat(form.data['reactivar']) if form.is_bound and form.data.get('reactivar') else sumar_meses(d0, 3)
        m = primer_dia(d0) if d0.day == 1 else sumar_meses(primer_dia(d0), 1)
        while m < hasta and len(meses) < 6:
            meses.append(m)
            m = sumar_meses(m, 1)
    except ValueError:
        pass
    return render(request, 'clientes/pausar.html', {'c': c, 's': s, 'form': form, 'meses': meses, 'saldo': c.saldo(),
                                                    'pausas': RegistroAuditoria.objects.filter(tipo_operacion='Pausar suscripción', entidad_afectada=c.nombre)})


@require_POST
def reactivar(request, pk):
    c = cliente_o_404(request.user, pk)
    try:
        srv.reactivar(c.suscripcion, request.user)
        messages.success(request, 'Suscripción reactivada: se facturará desde el próximo día 1.')
    except (srv.OperacionCliente, AttributeError) as e:
        messages.error(request, str(e))
    return redirect('clientes:ficha', pk=pk)


# ------------------------------------------------------------------ 2.12 Solicitar descuento (CU-26)
def descuento(request, pk):
    c = cliente_o_404(request.user, pk)
    s = c.suscripcion
    if not s or s.estado == 'CANCELADA':
        messages.warning(request, 'El cliente no tiene una suscripción en curso.')
        return redirect('clientes:ficha', pk=pk)
    inicio = max(sumar_meses(primer_dia(hoy()), 1), s.fecha_inicio)
    form = ExcepcionForm(request.POST or None, initial={'desde': inicio, 'hasta': ultimo_dia(sumar_meses(inicio, 2))})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            srv.solicitar_excepcion(s, request.user, d['tipo'], d.get('valor'), d['hasta'], d['motivo'], d['desde'])
            messages.success(request, 'Solicitud enviada a aprobación. Se aplicará cuando la apruebe un administrador.')
            return redirect('clientes:ficha', pk=pk)
        except srv.OperacionCliente as e:
            form.add_error(None, str(e))
    return render(request, 'clientes/descuento.html', {'c': c, 's': s, 'form': form,
                                                       'anteriores': s.excepciones.select_related('solicitud__aprobador').all()})


# ------------------------------------------------------------------ 2.13 Dar de baja (CU-17 · 2a)
def baja(request, pk):
    c = cliente_o_404(request.user, pk)
    form = BajaForm(request.POST or None, initial={'fecha': ultimo_dia(hoy())})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        try:
            srv.solicitar_baja(c, request.user, d['fecha'], d['motivo'], d.get('comentario', ''))
            messages.success(request, f'Baja registrada con fecha {d["fecha"]:%d/%m/%Y}. La deuda pendiente sigue su curso.')
            return redirect('clientes:ficha', pk=pk)
        except srv.OperacionCliente as e:
            form.add_error(None, str(e))
    pendientes = c.facturas.filter(estado__in=Factura.ESTADOS_PENDIENTES, importe_total__gt=0)
    return render(request, 'clientes/baja.html', {'c': c, 'form': form, 'pendientes': pendientes, 'saldo': c.saldo()})


# ------------------------------------------------------------------ 2.14 Activar facturación recurrente (CU-06)
def recurrente(request, pk):
    c = cliente_o_404(request.user, pk)
    cfg = config()
    form = RecurrenteForm(request.POST or None, initial={'fecha_inicio': hoy(), 'dia_vencimiento': cfg.plazo_pago_defecto})
    fecha = hoy()
    if form.is_bound and form.is_valid():
        fecha = form.cleaned_data['fecha_inicio']
    elif form.is_bound:
        try:
            from datetime import date
            fecha = date.fromisoformat(form.data.get('fecha_inicio'))
        except (TypeError, ValueError):
            pass
    no_prorr = bool(form.data.get('no_prorratear')) if form.is_bound else False
    previa = srv.previsualizar_alta(c, fecha, no_prorr)
    if request.method == 'POST' and form.is_valid() and request.POST.get('confirmar'):
        d = form.cleaned_data
        try:
            srv.activar_recurrente(c, request.user, d['fecha_inicio'], d['plan'], d['dia_vencimiento'], d['no_prorratear'])
            messages.success(request, 'Facturación recurrente activada.' + (' La primera factura se ha emitido y enviado.'
                                                                             if d['fecha_inicio'] <= hoy() and d['fecha_inicio'].day != 1 and not d['no_prorratear'] else ''))
            return redirect('clientes:ficha', pk=pk)
        except srv.OperacionCliente as e:
            form.add_error(None, str(e))
    ya = c.suscripciones.exclude(estado='CANCELADA').first()
    return render(request, 'clientes/recurrente.html', {'c': c, 'form': form, 'p': previa, 'ya': ya,
                                                        'dia_defecto': cfg.plazo_pago_defecto})


# ------------------------------------------------------------------ 2.15 Asignar responsable (CU-08)
@requiere_admin
def asignar(request):
    ids = [int(i) for i in (request.GET.get('ids') or request.POST.get('ids') or '').split(',') if i.isdigit()]
    clientes = list(Cliente.objects.vigentes().filter(pk__in=ids).select_related('responsable')) if ids else \
        list(Cliente.objects.vigentes().filter(responsable__isnull=True))
    if request.method == 'POST':
        nuevo = Usuario.objects.filter(pk=request.POST.get('responsable'), activo=True).first()
        if request.POST.get('modo') == 'quitar':
            nuevo = None
        elif not nuevo:
            messages.error(request, 'Elige el nuevo responsable.')
            return redirect(request.get_full_path())
        from informes.comandos import ReasignarClientesCommand
        r = _ejecutar_confirmada(ReasignarClientesCommand(clientes, request.user, nuevo))
        messages.success(request, f'{r.exitos} cliente{"s" if r.exitos != 1 else ""} asignado{"s" if r.exitos != 1 else ""}'
                                  f'{" a " + nuevo.nombre if nuevo else " sin responsable"}.')
        return redirect('clientes:lista')
    from cobros.models import Incidencia
    return render(request, 'clientes/asignar.html', {
        'clientes': clientes, 'ids': ','.join(str(c.pk) for c in clientes), 'usuarios': Usuario.objects.filter(activo=True),
        'n_facturas': Factura.objects.filter(cliente__in=clientes, estado__in=Factura.ESTADOS_PENDIENTES).count(),
        'n_incidencias': Incidencia.objects.filter(cliente__in=clientes, fecha_cierre__isnull=True).count()})


# ------------------------------------------------------------------ 2.17 Revisión anual de rango (CU-05)
def revision(request):
    pendientes = list(srv.pendientes_revision(request.user))
    sel_pk = request.GET.get('cliente') or (pendientes[0].pk if pendientes else None)
    c = cliente_o_404(request.user, sel_pk) if sel_pk else None
    form, propuesta = None, None
    if c:
        sim = srv.facturacion_simulada(c) if request.GET.get('simular') else None
        inicial = {'fecha_dato': hoy(), 'fecha_efecto': sumar_meses(primer_dia(hoy()), 1 if hoy().month != 12 else 1),
                   'facturacion': sim, 'fuente': 'Fuente simulada' if sim else 'Cuentas anuales'}
        form = RevisionForm(request.POST or None, initial=inicial)
        importe = None
        if form.is_bound and form.is_valid():
            importe = form.cleaned_data['facturacion']
        elif sim:
            importe = sim
        if importe is not None:
            nueva = TarifaRango.para_facturacion(importe)
            cuota_act = c.suscripcion.cuota_actual if c.suscripcion else c.tarifa_rango.cuota_mensual
            propuesta = {'rango': nueva, 'cuota': nueva.cuota_mensual, 'diferencia': nueva.cuota_mensual - cuota_act,
                         'cambia': nueva != c.tarifa_rango}
        if request.method == 'POST' and form.is_valid() and request.POST.get('accion') in ('guardar', 'sin_cambio'):
            d = form.cleaned_data
            facturacion = d['facturacion']
            if request.POST.get('accion') == 'sin_cambio':
                facturacion = c.tarifa_rango.facturacion_minima
            try:
                rev = srv.registrar_revision(c, request.user, facturacion, d['fuente'], d['fecha_dato'], d['fecha_efecto'],
                                             d.get('motivo_correccion', ''))
                messages.success(request, f'Revisión de {c.nombre} enviada a aprobación.' if rev.cambia_rango
                                 else f'Revisión de {c.nombre} registrada: el rango no cambia.')
                return redirect('clientes:revision')
            except srv.OperacionCliente as e:
                form.add_error(None, str(e))
    historial = c.revisiones.select_related('tarifa_rango_anterior', 'tarifa_rango_nueva')[:4] if c else []
    return render(request, 'clientes/revision.html', {'pendientes': pendientes, 'c': c, 'form': form, 'propuesta': propuesta,
                                                      'historial': historial, 'anio': hoy().year})


__all__ = ['timedelta', 'Suscripcion']
