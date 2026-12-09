"""Pantallas 1.x: acceso, trabajo diario, notificaciones, cuenta y búsqueda (CU-01, CU-22, CU-32)."""
import os
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from django.views.decorators.http import require_POST

from clientes.models import Cliente, ContactoCliente, clientes_visibles
from configuracion.servicios import auditar
from nucleo.dinero import formato_importe
from nucleo.fechas import hoy
from nucleo.permisos import cliente_o_404, factura_o_404, incidencia_o_404

from .forms import AccesoForm, CuentaForm, NuevaContrasenaForm, RecuperarForm
from .models import CANALES, CATEGORIAS_AVISO, Comentario, DelegacionTemporal, DocumentoAdjunto, Notificacion, Usuario
from .servicios import enviar_enlace_contrasena, procesar_menciones

MAX_INTENTOS = 5
BLOQUEO = timedelta(minutes=15)


# ------------------------------------------------------------------ 1.1 Login
def acceso(request):
    if request.user.is_authenticated:
        return redirect('usuarios:inicio')
    form = AccesoForm(request.POST or None)
    siguiente = request.GET.get('next') or request.POST.get('next') or ''
    if request.method == 'POST' and form.is_valid():
        correo = form.cleaned_data['correo'].lower()
        cuenta = Usuario.objects.filter(correo_corporativo__iexact=correo).first()
        if cuenta and cuenta.esta_bloqueado:
            minutos = int((cuenta.bloqueado_hasta - timezone.now()).total_seconds() // 60) + 1
            form.add_error(None, f'La cuenta está bloqueada por intentos fallidos. Vuelve a intentarlo en {minutos} min.')
        else:
            usuario = authenticate(request, correo_corporativo=correo, password=form.cleaned_data['password'])
            if usuario is None:
                if cuenta:
                    cuenta.intentos_fallidos += 1
                    if cuenta.intentos_fallidos >= MAX_INTENTOS:
                        cuenta.bloqueado_hasta = timezone.now() + BLOQUEO
                        cuenta.intentos_fallidos = 0
                        auditar(None, 'Bloqueo por intentos fallidos', cuenta.correo_corporativo, '', '15 minutos')
                    cuenta.save(update_fields=['intentos_fallidos', 'bloqueado_hasta'])
                form.add_error(None, 'El correo o la contraseña no son correctos.')
            else:
                usuario.intentos_fallidos = 0
                usuario.bloqueado_hasta = None
                usuario.save(update_fields=['intentos_fallidos', 'bloqueado_hasta'])
                login(request, usuario)
                destino = siguiente if url_has_allowed_host_and_scheme(siguiente, {request.get_host()}) else ''
                return redirect(reverse('usuarios:cargando') + (f'?next={destino}' if destino else ''))
    return render(request, 'usuarios/acceso.html', {'form': form, 'next': siguiente, 'max_intentos': MAX_INTENTOS})


# ------------------------------------------------------------------ 1.2 Cargando
def cargando(request):
    siguiente = request.GET.get('next', '')
    if not url_has_allowed_host_and_scheme(siguiente, {request.get_host()}) or not siguiente:
        siguiente = reverse('usuarios:inicio')
    return render(request, 'usuarios/cargando.html', {'siguiente': siguiente, 'n_clientes': clientes_visibles(request.user).count()})


@require_POST
def salir(request):
    logout(request)
    messages.info(request, 'Has cerrado la sesión.')
    return redirect('usuarios:login')


# ------------------------------------------------------------------ 1.4 / 1.5 Recuperar contraseña
def recuperar(request):
    form = RecuperarForm(request.POST or None)
    enviado = False
    if request.method == 'POST' and form.is_valid():
        u = Usuario.objects.filter(correo_corporativo__iexact=form.cleaned_data['correo'], activo=True).first()
        if u:
            enviar_enlace_contrasena(request, u)
            auditar(None, 'Recuperar contraseña', u.correo_corporativo, '', 'Enlace enviado')
        enviado = True
    return render(request, 'usuarios/recuperar.html', {'form': form, 'enviado': enviado})


def nueva_contrasena(request, uidb64, token):
    try:
        usuario = Usuario.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (Usuario.DoesNotExist, ValueError, TypeError, OverflowError):
        usuario = None
    valido = usuario is not None and usuario.activo and default_token_generator.check_token(usuario, token)
    form = NuevaContrasenaForm(usuario, request.POST or None)
    if valido and request.method == 'POST' and form.is_valid():
        usuario.set_password(form.cleaned_data['password1'])
        usuario.invitacion_pendiente = False
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        usuario.save()
        auditar(usuario, 'Cambiar contraseña', usuario.correo_corporativo, '', 'Por enlace')
        login(request, usuario, backend='django.contrib.auth.backends.ModelBackend')
        return redirect('usuarios:cargando')
    return render(request, 'usuarios/nueva_contrasena.html', {'form': form, 'valido': valido, 'usuario': usuario})


# ------------------------------------------------------------------ 1.3 Inicio (trabajo diario, FR48)
def tareas_del_dia(u):
    from cobros.models import Incidencia
    from cobros.servicios import cobros_por_conciliar
    from clientes.models import Suscripcion
    from clientes.servicios import pendientes_revision
    from facturacion.aprobaciones import pendientes_para, visibles
    from facturacion.models import Factura
    h = hoy()
    visibles_c = clientes_visibles(u)
    facturas = Factura.objects.filter(cliente__in=visibles_c).select_related('cliente')
    t = []
    for f in facturas.filter(estado='EMITIDA', fecha_vencimiento__range=(h, h + timedelta(days=3)), importe_total__gt=0).order_by('fecha_vencimiento')[:4]:
        cuando = 'hoy' if f.fecha_vencimiento == h else f'el {f.fecha_vencimiento:%d/%m}'
        t.append(('reloj', 'rojo' if f.fecha_vencimiento == h else 'ambar', f'Vence {cuando} la factura {f.numero_completo}',
                  f'{f.cliente.nombre} · {formato_importe(f.importe_total, f.moneda)}', 'Ver factura', reverse('facturacion:detalle', args=[f.pk])))
    vencidas = facturas.filter(estado='VENCIDA').count()
    if vencidas:
        t.append(('alerta', 'rojo', f'Tienes {vencidas} factura{"s" if vencidas > 1 else ""} vencida{"s" if vencidas > 1 else ""}',
                  'Los recordatorios siguen saliendo solos', 'Ver', reverse('facturacion:lista') + '?estado=VENCIDA'))
    if u.es_admin:
        n = cobros_por_conciliar().count()
        if n:
            c = cobros_por_conciliar().first()
            t.append(('cobros', 'ambar', f'{"Un cobro no coincide" if n == 1 else f"{n} cobros no coinciden"} con ninguna factura',
                      f'{formato_importe(c.importe, c.moneda)} · hay que conciliarlo a mano', 'Conciliar', reverse('cobros:conciliar', args=[c.pk])))
    for inc in Incidencia.objects.filter(tipo='ENTREGA', fecha_cierre__isnull=True, cliente__in=visibles_c).select_related('cliente')[:3]:
        t.append(('mail', 'rojo', 'No se ha podido enviar una factura', f'{inc.cliente.nombre} · revisa el email de contacto', 'Corregir',
                  reverse('clientes:contactos', args=[inc.cliente_id])))
    pend = pendientes_para(u).count() if u.es_admin else 0
    if pend:
        t.append(('aprobaciones', 'azul', f'Tienes {pend} solicitud{"es" if pend > 1 else ""} por aprobar', 'Descuentos, cambios de rango y facturas',
                  'Revisar', reverse('facturacion:aprobaciones')))
    rechazadas = visibles(u).filter(solicitante=u, estado='RECHAZADA', fecha_resolucion__gte=timezone.now() - timedelta(days=3)).first()
    if rechazadas:
        t.append(('cruz', 'rojo', 'Han rechazado una de tus solicitudes', rechazadas.titulo, 'Ver', reverse('facturacion:resueltas')))
    for inc in Incidencia.objects.filter(fecha_cierre__isnull=True, fecha_revision__lte=h).filter(Q(responsable=u) | Q(cliente__in=visibles_c)).distinct()[:3]:
        t.append(('alerta', 'azul', 'Hoy toca revisar una disputa' if inc.es_disputa else 'Hoy toca revisar una incidencia',
                  f'{inc.cliente.nombre if inc.cliente else ""}{" · " + inc.factura.numero_completo if inc.factura else ""}', 'Abrir',
                  reverse('cobros:incidencia', args=[inc.pk])))
    mias = Incidencia.objects.filter(responsable=u, fecha_cierre__isnull=True).exclude(tipo='ENTREGA').exclude(fecha_revision__lte=h).count()
    if mias:
        t.append(('mensaje', 'suave', f'Tienes {mias} incidencia{"s" if mias > 1 else ""} asignada{"s" if mias > 1 else ""}',
                  'Coordina su resolución con tus compañeros', 'Ver', reverse('cobros:panel')))
    revision = pendientes_revision(u).count()
    if revision and h.month in (11, 12, 1):
        primero = pendientes_revision(u).first()
        t.append(('informes', 'suave', 'Revisión anual de rango', f'{revision} cliente{"s" if revision > 1 else ""} · empezando por {primero.nombre}',
                  'Revisar', reverse('clientes:revision')))
    for s in Suscripcion.objects.filter(cliente__in=visibles_c, estado='PAUSADA', fecha_reactivacion_prevista__range=(h, h + timedelta(days=7))).select_related('cliente')[:2]:
        t.append(('reloj', 'ambar', 'Termina la pausa de una suscripción', f'{s.cliente.nombre} · reactivar el {s.fecha_reactivacion_prevista:%d/%m}',
                  'Ver cliente', reverse('clientes:ficha', args=[s.cliente_id])))
    if u.es_admin:
        sin = Cliente.objects.vigentes().filter(responsable__isnull=True).count()
        if sin:
            t.append(('clientes', 'suave', f'Hay {sin} cliente{"s" if sin > 1 else ""} sin responsable', 'Solo administración', 'Asignar',
                      reverse('clientes:lista') + '?responsable=ninguno'))
    return t


def inicio(request):
    from facturacion.aprobaciones import pendientes_para
    from informes.servicios import kpis
    u = request.user
    k = kpis(u, 'mes')
    delegacion = DelegacionTemporal.objects.filter(sustituto=u, fecha_inicio__lte=hoy(), fecha_fin__gte=hoy()).select_related('titular').first()
    partes = [u.get_rol_display(), f'{Cliente.objects.vigentes().filter(responsable=u).count()} clientes asignados']
    if delegacion:
        partes.append(f'cubres a {delegacion.titular} hasta el {delegacion.fecha_fin:%d/%m}')
    hora = timezone.localtime().hour
    saludo = 'Buenos días' if hora < 14 else ('Buenas tardes' if hora < 21 else 'Buenas noches')
    return render(request, 'usuarios/inicio.html', {
        'saludo': saludo, 'subtitulo': ' · '.join(partes), 'k': k,
        'aprobar': pendientes_para(u).count() if u.es_admin else 0,
        'tareas': tareas_del_dia(u),
        'notis': Notificacion.objects.filter(usuario=u).order_by('-fecha_creacion')[:12],
    })


# ------------------------------------------------------------------ 1.6 Notificaciones (FR46)
def notificaciones(request):
    u = request.user
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'leer_todas':
            Notificacion.objects.filter(usuario=u, estado='NO_LEIDA').update(estado='LEIDA')
            messages.success(request, 'Todas las notificaciones están marcadas como leídas.')
        elif accion in ('atendida', 'leida', 'no_leida'):
            n = get_object_or_404(Notificacion, pk=request.POST.get('id'), usuario=u)
            n.estado = {'atendida': 'ATENDIDA', 'leida': 'LEIDA', 'no_leida': 'NO_LEIDA'}[accion]
            n.save(update_fields=['estado'])
        return redirect(request.get_full_path())
    filtro = request.GET.get('ver', 'todas')
    categorias = request.GET.getlist('cat') or [c for c, _ in CATEGORIAS_AVISO]
    qs = Notificacion.objects.filter(usuario=u, categoria__in=categorias)
    if filtro == 'sin_leer':
        qs = qs.filter(estado='NO_LEIDA')
    elif filtro == 'menciones':
        qs = qs.filter(categoria='MENCION')
    return render(request, 'usuarios/notificaciones.html', {
        'notis': qs[:200], 'filtro': filtro, 'categorias': CATEGORIAS_AVISO, 'marcadas': categorias,
        'sin_leer': Notificacion.objects.filter(usuario=u, estado='NO_LEIDA').count()})


def abrir_notificacion(request, pk):
    n = get_object_or_404(Notificacion, pk=pk, usuario=request.user)
    if n.estado == 'NO_LEIDA':
        n.estado = 'LEIDA'
        n.save(update_fields=['estado'])
    try:
        return redirect(n.url)
    except Exception:  # noqa: BLE001 - el elemento ya no existe
        return redirect('usuarios:notificaciones')


# ------------------------------------------------------------------ 1.7 Mi cuenta y avisos (FR46.2)
def cuenta(request):
    u = request.user
    form = CuentaForm(request.POST or None, instance=u)
    if request.method == 'POST' and form.is_valid():
        form.save()
        prefs = {}
        for cat, _ in CATEGORIAS_AVISO:
            prefs[cat] = [c for c, _ in CANALES if request.POST.get(f'{cat}_{c}')]
        u.preferencias_avisos = prefs
        if form.cleaned_data.get('nueva'):
            u.set_password(form.cleaned_data['nueva'])
            auditar(u, 'Cambiar contraseña', u.correo_corporativo, '', 'Desde su cuenta')
        u.save()
        if form.cleaned_data.get('nueva'):
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, u)
        messages.success(request, 'Se han guardado tus datos y tus avisos.')
        return redirect('usuarios:cuenta')
    matriz = [(cat, nombre, [(c, c in u.canales_para(cat)) for c, _ in CANALES]) for cat, nombre in CATEGORIAS_AVISO]
    delegaciones = DelegacionTemporal.objects.filter(Q(sustituto=u) | Q(titular=u), fecha_fin__gte=hoy()).select_related('titular', 'sustituto')
    return render(request, 'usuarios/cuenta.html', {'form': form, 'matriz': matriz, 'canales': CANALES, 'delegaciones': delegaciones,
                                                    'ultimo': u.last_login})


# ------------------------------------------------------------------ 1.8 Búsqueda global (FR8)
def buscar(request):
    from facturacion.models import Factura, Presupuesto
    q = (request.GET.get('q') or '').strip()
    visibles = clientes_visibles(request.user)
    clientes, facturas, presupuestos = [], [], []
    if q:
        contactos = ContactoCliente.objects.filter(Q(nombre__icontains=q) | Q(email__icontains=q)).values_list('cliente_id', flat=True)
        clientes = visibles.filter(Q(razon_social__icontains=q) | Q(nombre_comercial__icontains=q) | Q(nif__icontains=q.replace(' ', ''))
                                   | Q(pk__in=list(contactos))).select_related('responsable')[:30]
        filtro = Q(cliente__razon_social__icontains=q) | Q(cliente__nombre_comercial__icontains=q)
        if '-' in q and q.rsplit('-', 1)[-1].isdigit():
            serie, num = q.upper().rsplit('-', 1)
            filtro = Q(serie=serie, numero=int(num)) | Q(serie__icontains=serie, numero=int(num))
        elif q.isdigit():
            filtro |= Q(numero=int(q))
        facturas = list(Factura.objects.filter(filtro, cliente__in=visibles, numero__isnull=False).select_related('cliente')[:30])
        pres = Presupuesto.objects.filter(cliente__in=visibles).filter(
            Q(cliente__razon_social__icontains=q) | Q(cliente__nombre_comercial__icontains=q)
            | (Q(numero=int(q.rsplit('-', 1)[-1])) if q.rsplit('-', 1)[-1].isdigit() else Q(pk=None))).select_related('cliente')[:10]
        presupuestos = list(pres)
    recientes = visibles.filter(pk__in=request.session.get('recientes', []))
    recientes = sorted(recientes, key=lambda c: request.session.get('recientes', []).index(c.pk))
    favoritos = visibles.filter(favoritos__usuario=request.user)
    return render(request, 'usuarios/buscar.html', {'q': q, 'clientes': clientes, 'facturas': facturas, 'presupuestos': presupuestos, 'recientes': recientes[:6],
                                                    'favoritos': favoritos[:6]})


# ------------------------------------------------------------------ comentarios y adjuntos (FR49, FR50)
def _elemento(usuario, tipo, pk):
    if tipo == 'cliente':
        c = cliente_o_404(usuario, pk)
        return {'cliente': c}, c.nombre, ('CLIENTE', c.pk), reverse('clientes:actividad', args=[c.pk])
    if tipo == 'factura':
        f = factura_o_404(usuario, pk)
        return {'factura': f}, f'{f.numero_completo} · {f.cliente.nombre}', ('FACTURA', f.pk), reverse('facturacion:detalle', args=[f.pk])
    if tipo == 'incidencia':
        i = incidencia_o_404(usuario, pk)
        return {'incidencia': i}, i.titulo, ('INCIDENCIA', i.pk), reverse('cobros:incidencia', args=[i.pk])
    raise Http404


@require_POST
def comentar(request, tipo, pk):
    destino, sobre, elemento, volver = _elemento(request.user, tipo, pk)
    texto = (request.POST.get('texto') or '').strip()
    if texto:
        c = Comentario.objects.create(autor=request.user, texto=texto[:4000],
                                      restringido_solo_admin=bool(request.POST.get('restringido')) and request.user.es_admin, **destino)
        procesar_menciones(c, request.user, sobre, elemento)
        messages.success(request, 'Comentario añadido.')
    return redirect(request.POST.get('volver') or volver)


@require_POST
def adjuntar(request, tipo, pk):
    destino, sobre, _, volver = _elemento(request.user, tipo, pk)
    archivo = request.FILES.get('archivo')
    if not archivo:
        messages.error(request, 'Elige un fichero.')
        return redirect(volver)
    extension = os.path.splitext(archivo.name)[1].lower().lstrip('.')
    if extension not in settings.ADJUNTOS_FORMATOS:
        messages.error(request, 'Formato no permitido. Usa PDF, CSV, JPG, PNG o ZIP.')
    elif archivo.size > settings.ADJUNTOS_TAMANO_MAX:
        messages.error(request, 'El fichero supera los 10 MB.')
    else:
        formato = {'jpeg': 'JPG'}.get(extension, extension.upper())
        tipos = dict(DocumentoAdjunto.TIPOS)
        DocumentoAdjunto.objects.create(usuario=request.user, nombre_archivo=archivo.name[:200], archivo=archivo, formato=formato,
                                        tipo=request.POST.get('tipo') if request.POST.get('tipo') in tipos else 'OTRO',
                                        descripcion=(request.POST.get('descripcion') or '')[:200], tamano_bytes=archivo.size, **destino)
        auditar(request.user, 'Adjuntar documento', sobre, '', archivo.name)
        messages.success(request, 'Documento adjuntado.')
    return redirect(request.POST.get('volver') or volver)
