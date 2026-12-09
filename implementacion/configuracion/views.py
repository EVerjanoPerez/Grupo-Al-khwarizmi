"""Pantallas 7.x: configuración, equipo, auditoría y salud del sistema (CU-02, CU-03, CU-04, CU-07, CU-13,
CU-20, CU-24, CU-32, CU-34, CU-35)."""
import csv
import io
from datetime import timedelta
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from clientes.models import Cliente, ContactoCliente
from clientes.servicios import OperacionCliente, cancelar_delegacion, crear_delegacion
from cobros.pasarelas import obtener_pasarela
from cobros.servicios import consultar_pasarelas, enviar_recordatorios
from facturacion.generacion import generar_mensual
from facturacion.models import Envio, Factura, Presupuesto
from nucleo.cifrado import cifrar, descifrar, enmascarar
from nucleo.dinero import a_decimal, porcentaje
from nucleo.fechas import hoy
from nucleo.mensajeria import obtener_mensajeria
from nucleo.permisos import requiere_admin, requiere_gestion_usuarios, requiere_superadmin
from nucleo.tareas import en_segundo_plano
from usuarios.models import AlertaCorporativa, DelegacionTemporal, Usuario
from usuarios.servicios import enviar_enlace_contrasena, invalidar_sesiones

from . import procesos
from .forms import (AlertaForm, CopiasForm, EmisorForm, FacturacionForm, FestivoForm, InvitarForm, PlantillaForm, PlazosForm,
                    UmbralesForm)
from .models import (ConexionPasarela, CopiaSeguridad, EjecucionProceso, Festivo, Impuesto, Moneda, PeriodoContable,
                     PlantillaMensaje, RegistroAuditoria, TarifaRango)
from .servicios import VARIABLES, auditar, config, renderizar


def _guardar_config(request, form, nombre):
    """Los cambios de configuración se validan, se auditan y solo afectan a los elementos nuevos (FR55)."""
    if not request.user.es_superadmin:
        raise PermissionDenied('Solo superadministración puede cambiar la configuración global.')
    antes = {c: str(getattr(form.instance.__class__.obtener_instancia(), c)) for c in form.changed_data}
    form.save()
    for campo in form.changed_data:
        auditar(request.user, 'Configuración', f'{nombre} · {form.fields[campo].label}', antes.get(campo, ''),
                str(form.cleaned_data[campo]))
    messages.success(request, 'Cambios guardados. Solo afectan a lo que se cree a partir de ahora.' if form.changed_data else 'No había cambios.')


# ------------------------------------------------------------------ 7.1 Configuración
@requiere_admin
def inicio(request):
    cfg = config()
    procesos.asegurar_periodos()
    ultima = {t: EjecucionProceso.objects.filter(tipo_proceso=t).first() for t in ('GENERACION_MENSUAL', 'CONSULTA_COBROS')}
    copia = CopiaSeguridad.objects.first()
    sin_cerrar = PeriodoContable.objects.filter(cerrado=False, tipo='MENSUAL', fecha_fin__lt=hoy()).order_by('fecha_inicio').first()
    estado = [
        ('Copia de seguridad', f'{copia.fecha_creacion:%d/%m %H:%M}' if copia else 'Nunca', 'configuracion:procesos', 'verde' if copia and copia.verificada else 'ambar'),
        ('Generación mensual', ultima['GENERACION_MENSUAL'].resumen if ultima['GENERACION_MENSUAL'] else 'Sin ejecutar', 'configuracion:procesos',
         'verde' if ultima['GENERACION_MENSUAL'] and not ultima['GENERACION_MENSUAL'].total_errores else 'ambar'),
        ('Consulta de cobros', timezone.localtime(ultima['CONSULTA_COBROS'].fecha_inicio).strftime('%d/%m %H:%M') if ultima['CONSULTA_COBROS'] else 'Sin ejecutar',
         'configuracion:cobros', 'verde' if ultima['CONSULTA_COBROS'] else 'ambar'),
        (f'Periodo de {sin_cerrar.nombre.lower()}' if sin_cerrar else 'Periodos', 'sin cerrar' if sin_cerrar else 'todos cerrados',
         'configuracion:periodos', 'ambar' if sin_cerrar else 'verde'),
        ('Alertas corporativas', f'{AlertaCorporativa.objects.filter(activa=True).count()} activas', 'configuracion:alertas', 'verde'),
        ('Auditoría', f'{RegistroAuditoria.objects.filter(fecha_hora__month=hoy().month, fecha_hora__year=hoy().year).count()} operaciones este mes',
         'configuracion:auditoria', 'suave'),
        ('Datos personales', f'{ContactoCliente.objects.filter(anonimizado=True).count()} contactos anonimizados', 'configuracion:datos', 'suave'),
    ]
    stripe = ConexionPasarela.objects.filter(proveedor='STRIPE', activa=True).exists()
    ajustes = [
        ('Serie de facturas', cfg.serie('PUNTUAL'), 'configuracion:facturacion'), ('IVA general', f'{porcentaje(cfg.impuesto_defecto)} %', 'configuracion:facturacion'),
        ('Aprobación desde', f'{cfg.umbral_aprobacion_inferior:,.0f} €'.replace(',', '.'), 'configuracion:tarifas'),
        ('Rangos', f'{TarifaRango.objects.count()} tramos', 'configuracion:tarifas'),
        ('Plazo de pago', f'{cfg.plazo_pago_defecto} días', 'configuracion:plazos'),
        ('Recordatorios', f'días {cfg.dia_primer_recordatorio} y {cfg.dia_segundo_recordatorio}', 'configuracion:plazos'),
        ('Plantillas', f'{PlantillaMensaje.objects.count()} activas', 'configuracion:plantillas'),
        ('Cobros', 'Stripe' if stripe else 'Sin conectar', 'configuracion:cobros')]
    equipo = Usuario.objects.filter(activo=True).annotate(n=Count('clientes'))
    return render(request, 'configuracion/inicio.html', {'cfg': cfg, 'estado': estado, 'ajustes': ajustes, 'equipo': equipo[:6],
                                                         'n_equipo': equipo.count(), 'clave': 'inicio'})


# ------------------------------------------------------------------ 7.2 / 7.3 / 7.4 Usuarios
@requiere_admin
def usuarios(request):
    lista = Usuario.objects.annotate(n=Count('clientes', filter=Q(clientes__eliminado=False))).order_by('-activo', 'nombre')
    puede = request.user.es_superadmin or request.user.puede_gestionar_usuarios
    return render(request, 'configuracion/usuarios.html', {'lista': lista, 'puede': puede, 'clave': 'usuarios',
                                                           'roles': Usuario.Rol.choices})


@requiere_gestion_usuarios
def invitar(request):
    cfg = config()
    form = InvitarForm(request.POST or None, invitador=request.user, dominio=cfg.dominio_correo)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        u = Usuario.objects.create_user(d['correo'], d['nombre'], None, rol=d['rol'], puede_gestionar_usuarios=d['puede_gestionar_usuarios'],
                                        invitacion_pendiente=True, fecha_invitacion=timezone.now())
        enviar_enlace_contrasena(request, u, 'INVITACION_USUARIO')
        auditar(request.user, 'Invitar usuario', u.correo_corporativo, '', u.get_rol_display())
        messages.success(request, f'Invitación enviada a {u.correo_corporativo}.')
        return redirect('configuracion:usuarios')
    pendientes = Usuario.objects.filter(invitacion_pendiente=True, activo=True)
    return render(request, 'configuracion/invitar.html', {'form': form, 'pendientes': pendientes, 'clave': 'usuarios', 'dominio': cfg.dominio_correo})


@require_POST
@requiere_gestion_usuarios
def gestionar_usuario(request, pk):
    u = get_object_or_404(Usuario, pk=pk)
    accion = request.POST.get('accion')
    if u == request.user and accion in ('desactivar', 'rol'):
        messages.error(request, 'No puedes desactivarte ni cambiar tu propio rol.')
        return redirect('configuracion:usuarios')
    if u.es_superadmin and not request.user.es_superadmin:
        raise PermissionDenied('Solo otro superadministrador puede modificar a un superadministrador.')
    if accion == 'desactivar':
        motivo = request.POST.get('motivo', '').strip()
        u.activo, u.motivo_desactivacion = False, motivo
        u.save(update_fields=['activo', 'motivo_desactivacion'])
        cerradas = invalidar_sesiones(u)
        auditar(request.user, 'Desactivar usuario', u.correo_corporativo, 'Activo', f'Desactivado · {motivo}')
        messages.success(request, f'{u} desactivado. Se han cerrado {cerradas} sesión(es). Su historial se conserva.')
    elif accion == 'reactivar':
        u.activo = True
        u.save(update_fields=['activo'])
        auditar(request.user, 'Reactivar usuario', u.correo_corporativo, 'Desactivado', 'Activo')
        messages.success(request, f'{u} vuelve a tener acceso.')
    elif accion == 'reenviar':
        enviar_enlace_contrasena(request, u, 'INVITACION_USUARIO')
        messages.success(request, f'Invitación reenviada a {u.correo_corporativo}.')
    elif accion == 'rol':
        rol = request.POST.get('rol')
        if rol == 'SUPERADMIN' and not request.user.es_superadmin:
            raise PermissionDenied('Solo un superadministrador puede asignar ese rol.')
        if rol in dict(Usuario.Rol.choices):
            antes = u.get_rol_display()
            u.rol = rol
            u.puede_gestionar_usuarios = bool(request.POST.get('puede_gestionar_usuarios'))
            u.save(update_fields=['rol', 'puede_gestionar_usuarios'])
            auditar(request.user, 'Cambiar rol', u.correo_corporativo, antes, u.get_rol_display())
            messages.success(request, f'Rol de {u} actualizado.')
    return redirect('configuracion:usuarios')


# ------------------------------------------------------------------ 7.5 Delegación temporal (CU-07)
@requiere_admin
def delegaciones(request):
    usuarios_ = Usuario.objects.filter(activo=True)
    titular = usuarios_.filter(pk=request.GET.get('titular') or request.POST.get('titular')).first()
    if request.method == 'POST':
        if request.POST.get('cancelar'):
            d = get_object_or_404(DelegacionTemporal, pk=request.POST['cancelar'])
            cancelar_delegacion(d, request.user)
            messages.success(request, 'Delegación cancelada.')
            return redirect('configuracion:delegaciones')
        from datetime import date
        try:
            sustituto = usuarios_.get(pk=request.POST.get('sustituto'))
            desde, hasta = date.fromisoformat(request.POST['desde']), date.fromisoformat(request.POST['hasta'])
            clientes = Cliente.objects.vigentes().filter(responsable=titular)
            if request.POST.get('alcance') == 'algunos':
                clientes = clientes.filter(pk__in=request.POST.getlist('clientes'))
            crear_delegacion(titular, sustituto, desde, hasta, list(clientes), request.user)
            messages.success(request, f'Delegación creada: {sustituto} cubre a {titular} hasta el {hasta:%d/%m/%Y}.')
            return redirect('configuracion:delegaciones')
        except (OperacionCliente, Usuario.DoesNotExist, ValueError, KeyError) as e:
            messages.error(request, str(e) or 'Revisa los datos.')
    activas = DelegacionTemporal.objects.filter(fecha_fin__gte=hoy()).select_related('titular', 'sustituto')
    clientes_titular = Cliente.objects.vigentes().filter(responsable=titular) if titular else []
    return render(request, 'configuracion/delegaciones.html', {'usuarios': usuarios_, 'titular': titular, 'activas': activas,
                                                               'clientes': clientes_titular, 'hoy': hoy(), 'clave': 'delegaciones',
                                                               'fin': hoy() + timedelta(days=14)})


# ------------------------------------------------------------------ 7.6 Series, impuestos y monedas (CU-03)
@requiere_admin
def facturacion(request):
    cfg = config()
    form = FacturacionForm(request.POST or None, instance=cfg)
    if request.method == 'POST':
        if not request.user.es_superadmin:
            raise PermissionDenied
        accion = request.POST.get('accion')
        if accion == 'impuesto':
            nombre, pct = request.POST.get('nombre', '').strip(), a_decimal(request.POST.get('porcentaje'), None)
            if nombre and pct is not None and 0 <= pct <= 100:
                Impuesto.objects.create(nombre=nombre, porcentaje=pct)
                auditar(request.user, 'Configuración', 'Impuestos', '', f'{nombre} {pct} %')
                messages.success(request, 'Impuesto añadido.')
            else:
                messages.error(request, 'Indica el nombre y un porcentaje entre 0 y 100.')
        elif accion == 'quitar_impuesto':
            i = get_object_or_404(Impuesto, pk=request.POST.get('id'))
            i.activo = not i.activo
            i.save()
            auditar(request.user, 'Configuración', f'Impuesto {i.nombre}', '', 'Activo' if i.activo else 'Desactivado')
        elif accion == 'moneda':
            codigo = request.POST.get('codigo', '').strip().upper()[:3]
            cambio = a_decimal(request.POST.get('tipo_cambio'), None)
            if len(codigo) == 3 and cambio and cambio > 0:
                m, _ = Moneda.objects.update_or_create(codigo=codigo, defaults={'nombre': request.POST.get('nombre') or codigo, 'tipo_cambio': cambio, 'activa': True})
                auditar(request.user, 'Configuración', f'Moneda {codigo}', '', f'1 {codigo} = {cambio} {cfg.moneda_base}')
                messages.success(request, f'Moneda {codigo} guardada.')
            else:
                messages.error(request, 'Indica un código de 3 letras y un tipo de cambio positivo.')
        elif form.is_valid():
            _guardar_config(request, form, 'Series, impuestos y monedas')
        return redirect('configuracion:facturacion')
    series = []
    for tipo, uso in (('PUNTUAL', 'Facturas'), ('RECTIFICATIVA', 'Rectificativas'), ('PRESUPUESTO', 'Presupuestos')):
        s = cfg.serie(tipo)
        modelo = Presupuesto if tipo == 'PRESUPUESTO' else Factura
        ultimo = modelo.objects.filter(serie=s).order_by('-numero').values_list('numero', flat=True).first() or 0
        series.append((s, uso, f'{s}-{ultimo + 1:04d}'))
    return render(request, 'configuracion/facturacion.html', {'form': form, 'series': series, 'impuestos': Impuesto.objects.all(),
                                                              'monedas': Moneda.objects.all(), 'cfg': cfg, 'clave': 'facturacion'})


# ------------------------------------------------------------------ 7.7 Tarifas y umbrales (CU-03, CU-05)
@requiere_admin
def tarifas(request):
    cfg = config()
    form = UmbralesForm(request.POST or None, instance=cfg)
    if request.method == 'POST':
        if not request.user.es_superadmin:
            raise PermissionDenied
        if request.POST.get('accion') == 'tarifas':
            for t in TarifaRango.objects.all():
                cuota = a_decimal(request.POST.get(f'cuota_{t.pk}'), None)
                if cuota is not None and cuota != t.cuota_mensual and cuota > 0:
                    auditar(request.user, 'Configuración', f'Tarifa rango {t.nombre}', str(t.cuota_mensual), str(cuota))
                    t.cuota_mensual, t.fecha_efecto = cuota, hoy()
                    t.save()
            messages.success(request, 'Tarifas guardadas. No cambian las facturas ya emitidas ni las suscripciones en curso.')
        elif form.is_valid():
            _guardar_config(request, form, 'Umbrales')
        else:
            messages.error(request, 'Revisa los umbrales.')
        return redirect('configuracion:tarifas')
    tarifas_ = TarifaRango.objects.annotate(n=Count('clientes', filter=Q(clientes__eliminado=False, clientes__estado='ACTIVO')))
    return render(request, 'configuracion/tarifas.html', {'form': form, 'tarifas': tarifas_, 'clave': 'tarifas'})


# ------------------------------------------------------------------ 7.8 Plazos y recordatorios (CU-03, CU-19)
@requiere_admin
def plazos(request):
    from cobros.servicios import calendario_ejemplo
    cfg = config()
    form = PlazosForm(request.POST or None, instance=cfg)
    festivo = FestivoForm(request.POST or None if request.POST.get('accion') == 'festivo' else None)
    if request.method == 'POST':
        if not request.user.es_superadmin:
            raise PermissionDenied
        accion = request.POST.get('accion')
        if accion == 'festivo' and festivo.is_valid():
            festivo.save()
            auditar(request.user, 'Configuración', 'Calendario laboral', '', f'{festivo.instance}')
            messages.success(request, 'Festivo añadido.')
            return redirect('configuracion:plazos')
        if accion == 'quitar_festivo':
            f = get_object_or_404(Festivo, pk=request.POST.get('fecha'))
            auditar(request.user, 'Configuración', 'Calendario laboral', str(f), 'Eliminado')
            f.delete()
            return redirect('configuracion:plazos')
        if accion == 'plazos' and form.is_valid():
            _guardar_config(request, form, 'Plazos y recordatorios')
            return redirect('configuracion:plazos')
    return render(request, 'configuracion/plazos.html', {'form': form, 'festivo': festivo, 'clave': 'plazos',
                                                         'festivos': Festivo.objects.filter(fecha__gte=hoy() - timedelta(days=30)),
                                                         'ejemplo': calendario_ejemplo(cfg.plazo_pago_defecto)})


# ------------------------------------------------------------------ 7.9 Plantillas de mensajes (FR36)
EJEMPLO = {'empresa': 'Panadería Lucía S.L.', 'contacto': 'María Lucía', 'numero': 'F-2026-0412', 'importe': '89,00 €',
           'vencimiento': '08/12/2026', 'responsable': 'Laura Martín', 'soporte': 'soporte@turbineh.com',
           'telefono_soporte': '900 000 000', 'enlace': 'https://facturacion.turbineh.com/…', 'nombre': 'Marta', 'validez': '28/12/2026'}


@requiere_admin
def plantillas(request):
    tipos = PlantillaMensaje.TipoEvento.choices
    tipo = request.GET.get('tipo', 'RECORDATORIO_PREVIO')
    idioma = request.GET.get('idioma', 'es')
    canal = request.GET.get('canal', 'EMAIL')
    p, _ = PlantillaMensaje.objects.get_or_create(tipo_evento=tipo, idioma=idioma, canal=canal, defaults={'cuerpo': ''})
    form = PlantillaForm(request.POST or None, instance=p)
    valores = {**EJEMPLO, 'soporte': config().soporte_email}
    if request.method == 'POST':
        if request.POST.get('accion') == 'prueba':
            asunto, _, _ = renderizar(request.POST.get('asunto', ''), valores)
            cuerpo, _, _ = renderizar(request.POST.get('cuerpo', ''), valores)
            r = obtener_mensajeria('EMAIL').enviar(request.user.correo_corporativo, f'[PRUEBA] {asunto}', cuerpo)
            messages.success(request, f'Prueba enviada a {request.user.correo_corporativo}.') if r.exitoso else messages.error(request, r.detalle)
            return redirect(request.get_full_path())
        if form.is_valid():
            _, desconocidas, _ = renderizar(form.cleaned_data['cuerpo'] + ' ' + form.cleaned_data['asunto'], valores)
            if desconocidas:
                messages.error(request, 'Hay variables que no existen: ' + ', '.join('{' + v + '}' for v in desconocidas))
            else:
                antes = PlantillaMensaje.objects.get(pk=p.pk).cuerpo
                obj = form.save(commit=False)
                obj.version += 1
                obj.modificada_por, obj.fecha_modificacion = request.user, timezone.now()
                obj.save()
                auditar(request.user, 'Editar plantilla', str(obj), antes, f'Versión {obj.version}: {obj.cuerpo}')
                messages.success(request, f'Plantilla guardada (versión {obj.version}).')
                return redirect(request.get_full_path())
    historial = RegistroAuditoria.objects.filter(tipo_operacion='Editar plantilla', entidad_afectada=str(p))[:5]
    import json
    return render(request, 'configuracion/plantillas.html', {
        'tipos': tipos, 'tipo': tipo, 'idioma': idioma, 'canal': canal, 'p': p, 'form': form, 'variables': VARIABLES,
        'ejemplo_json': json.dumps(valores, ensure_ascii=False), 'historial': historial, 'clave': 'plantillas'})


# ------------------------------------------------------------------ 7.10 Cuenta de cobros (CU-04)
@requiere_admin
def cobros(request):
    conexiones = {p: ConexionPasarela.objects.get_or_create(proveedor=p)[0] for p in ('STRIPE', 'REVOLUT')}
    if request.method == 'POST':
        accion = request.POST.get('accion')
        if accion == 'simular':
            from cobros.servicios import consultar_pasarelas
            ej = consultar_pasarelas(request.user, simular=int(request.POST.get('n', 3)))
            messages.success(request, f'Pagos simulados: {ej.resumen}.')
            return redirect('configuracion:cobros')
        if not request.user.es_superadmin:
            raise PermissionDenied
        c = conexiones.get(request.POST.get('proveedor'))
        if not c:
            return redirect('configuracion:cobros')
        if accion == 'guardar':
            if request.POST.get('clave_secreta'):
                c.api_key_cifrada = cifrar(request.POST['clave_secreta'].strip())
            if request.POST.get('webhook_secret'):
                c.webhook_secret_cifrado = cifrar(request.POST['webhook_secret'].strip())
            c.clave_publicable = request.POST.get('clave_publicable', c.clave_publicable).strip()
            c.cuenta = request.POST.get('cuenta', c.cuenta).strip()
            c.activa = bool(request.POST.get('activa'))
            c.save()
            auditar(request.user, 'Configuración', f'Pasarela {c.get_proveedor_display()}', '', 'Claves actualizadas (cifradas)')
            messages.success(request, 'Conexión guardada. Las claves se guardan cifradas.')
        elif accion == 'probar':
            ok, texto = obtener_pasarela(c.proveedor, c).probar_conexion()
            (messages.success if ok else messages.error)(request, texto)
        return redirect('configuracion:cobros')
    info = {}
    for p, c in conexiones.items():
        try:
            clave = enmascarar(descifrar(c.api_key_cifrada)) if c.api_key_cifrada else ''
        except ValueError:
            clave = 'No se puede descifrar (otra clave maestra)'
        info[p] = {'c': c, 'clave': clave, 'webhook': bool(c.webhook_secret_cifrado)}
    from cobros.models import Cobro
    return render(request, 'configuracion/cobros.html', {
        'info': info, 'clave': 'cobros', 'cobros_mes': Cobro.objects.filter(fecha_cobro__month=hoy().month, fecha_cobro__year=hoy().year).count(),
        'url_webhook': request.build_absolute_uri('/pasarela/stripe/webhook/')})


# ------------------------------------------------------------------ 7.11 Datos del emisor
@requiere_admin
def emisor(request):
    cfg = config()
    form = EmisorForm(request.POST or None, instance=cfg)
    if request.method == 'POST':
        if request.FILES.get('logo'):
            if not request.user.es_superadmin:
                raise PermissionDenied
            cfg.logo.save(request.FILES['logo'].name, request.FILES['logo'])
            auditar(request.user, 'Configuración', 'Logotipo del emisor', '', request.FILES['logo'].name)
            messages.success(request, 'Logotipo actualizado. Las facturas ya emitidas conservan su PDF original.')
            return redirect('configuracion:emisor')
        if form.is_valid():
            _guardar_config(request, form, 'Datos del emisor')
            return redirect('configuracion:emisor')
    return render(request, 'configuracion/emisor.html', {'form': form, 'cfg': cfg, 'clave': 'emisor'})


# ------------------------------------------------------------------ 7.12 Alertas corporativas (FR47)
@requiere_admin
def alertas(request):
    form = AlertaForm(request.POST or None if request.POST.get('accion') == 'crear' else None)
    if request.method == 'POST':
        if request.POST.get('accion') == 'alternar':
            a = get_object_or_404(AlertaCorporativa, pk=request.POST.get('id'))
            a.activa = not a.activa
            a.save(update_fields=['activa'])
            auditar(request.user, 'Configuración', f'Alerta {a.nombre}', '', 'Activada' if a.activa else 'Desactivada')
            return redirect('configuracion:alertas')
        if form.is_valid():
            a = form.save(commit=False)
            a.canales = form.cleaned_data['canales']
            a.creada_por = request.user
            a.save()
            form.save_m2m()
            auditar(request.user, 'Configuración', f'Alerta {a.nombre}', '', f'{a.get_condicion_display()} · {a.valor_umbral}')
            messages.success(request, 'Alerta creada.')
            return redirect('configuracion:alertas')
    lista = AlertaCorporativa.objects.prefetch_related('destinatarios')
    return render(request, 'configuracion/alertas.html', {'lista': lista, 'form': form, 'clave': 'alertas',
                                                          'activas': lista.filter(activa=True).count()})


# ------------------------------------------------------------------ 7.13 Cierre de periodos (FR31, CU-34)
@requiere_admin
def periodos(request):
    procesos.asegurar_periodos(12)
    lista = PeriodoContable.objects.filter(fecha_inicio__lte=hoy())
    sel = lista.filter(pk=request.GET.get('p') or request.POST.get('periodo')).first() or \
        lista.filter(cerrado=False, fecha_fin__lt=hoy()).order_by('fecha_inicio').first() or lista.first()
    if request.method == 'POST' and sel:
        try:
            if request.POST.get('accion') == 'cerrar':
                procesos.cerrar_periodo(sel, request.user)
                messages.success(request, f'Periodo {sel.nombre} cerrado.')
            elif request.POST.get('accion') == 'reabrir':
                procesos.reabrir_periodo(sel, request.user, request.POST.get('motivo', ''))
                messages.success(request, f'Periodo {sel.nombre} reabierto.')
        except (PermissionError, ValueError) as e:
            messages.error(request, str(e))
        return redirect(f'{request.path}?p={sel.pk}')
    return render(request, 'configuracion/periodos.html', {'lista': lista, 'sel': sel, 'r': procesos.resumen_periodo(sel) if sel else None,
                                                           'clave': 'periodos'})


# ------------------------------------------------------------------ 7.14 Datos personales (FR61, CU-35)
@requiere_admin
def datos(request):
    q = (request.GET.get('q') or '').strip()
    contactos = ContactoCliente.objects.filter(Q(nombre__icontains=q) | Q(email__icontains=q) | Q(telefono__icontains=q)).select_related('cliente')[:20] if q else []
    sel = ContactoCliente.objects.filter(pk=request.GET.get('id') or request.POST.get('id')).select_related('cliente').first()
    if request.method == 'POST' and sel:
        motivo = request.POST.get('motivo', '').strip()
        if not motivo:
            messages.error(request, 'Indica el motivo (por ejemplo, la petición recibida).')
        else:
            antes = f'{sel.nombre} · {sel.email} · {sel.telefono}'
            eliminar = request.POST.get('accion') == 'eliminar' and not Envio.objects.filter(destinatario__in=[sel.email, sel.telefono]).exists()
            if eliminar and sel.cliente.contactos.count() > 1:
                sel.delete()
                auditar(request.user, 'Eliminar datos personales', f'Contacto de {sel.cliente.nombre}', antes, f'Eliminado · {motivo}')
                messages.success(request, 'Contacto eliminado.')
            else:
                sel.nombre, sel.email, sel.telefono = f'Contacto anonimizado {sel.pk}', '', ''
                sel.cargo, sel.activo, sel.anonimizado, sel.recibe_email, sel.consiente_whatsapp = '', False, True, False, False
                sel.save()
                auditar(request.user, 'Anonimizar datos personales', f'Contacto de {sel.cliente.nombre}', antes, f'Anonimizado · {motivo}')
                messages.success(request, 'Datos anonimizados. Las facturas emitidas se conservan por obligación contable.')
            return redirect('configuracion:datos')
    uso = None
    if sel:
        uso = {'envios': Envio.objects.filter(destinatario__in=[x for x in (sel.email, sel.telefono) if x]).count(),
               'facturas': sel.cliente.facturas.filter(numero__isnull=False).count(),
               'comentarios': sel.cliente.comentarios.filter(texto__icontains=sel.nombre.split()[0]).count() if sel.nombre else 0}
    return render(request, 'configuracion/datos.html', {'q': q, 'contactos': contactos, 'sel': sel, 'uso': uso, 'clave': 'datos'})


# ------------------------------------------------------------------ 7.15 Auditoría (FR59, CU-20)
@requiere_superadmin
def auditoria(request):
    qs = RegistroAuditoria.objects.select_related('usuario')
    g = request.GET
    if g.get('usuario') == 'sistema':
        qs = qs.filter(usuario__isnull=True)
    elif g.get('usuario'):
        qs = qs.filter(usuario_id=g['usuario'])
    if g.get('operacion'):
        qs = qs.filter(tipo_operacion=g['operacion'])
    if g.get('q'):
        qs = qs.filter(Q(entidad_afectada__icontains=g['q']) | Q(valor_nuevo__icontains=g['q']) | Q(valor_anterior__icontains=g['q']))
    dias = int(g.get('dias') or 7)
    if dias:
        qs = qs.filter(fecha_hora__gte=timezone.now() - timedelta(days=dias))
    if g.get('exportar'):
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=';')
        w.writerow(['Fecha', 'Usuario', 'Operación', 'Elemento', 'Antes', 'Después'])
        for r in qs[:20000]:
            w.writerow([timezone.localtime(r.fecha_hora).strftime('%d/%m/%Y %H:%M'), r.usuario or 'Sistema', r.tipo_operacion,
                        r.entidad_afectada, r.valor_anterior, r.valor_nuevo])
        auditar(request.user, 'Exportar', 'Auditoría', '', f'{qs.count()} registros')
        resp = HttpResponse(buf.getvalue().encode('utf-8-sig'), content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = 'attachment; filename="auditoria.csv"'
        return resp
    pagina = Paginator(qs, 50).get_page(g.get('pagina'))
    return render(request, 'configuracion/auditoria.html', {
        'pagina': pagina, 'usuarios': Usuario.objects.all(), 'dias': dias, 'clave': 'auditoria',
        'operaciones': RegistroAuditoria.objects.values_list('tipo_operacion', flat=True).distinct().order_by('tipo_operacion')})


# ------------------------------------------------------------------ 7.16 Copias y procesos (FR56, FR58, FR60)
@requiere_admin
def procesos_vista(request):
    if request.method == 'POST':
        if not request.user.es_superadmin:
            raise PermissionDenied
        accion = request.POST.get('accion')
        acciones = {
            'copia': procesos.copia_seguridad, 'diarias': lambda u: procesos.tareas_diarias(hoy(), u),
            'recordatorios': lambda u: enviar_recordatorios(hoy(), u),
            'cobros': consultar_pasarelas,
            'mensual': lambda u: generar_mensual(hoy(), u),
            'revision': procesos.campana_revision_anual,
        }
        if accion in acciones:
            try:
                ej = acciones[accion](request.user)
                messages.success(request, f'{ej.get_tipo_proceso_display()}: {ej.resumen or ej.get_estado_display()}.')
            except Exception as e:  # noqa: BLE001
                messages.error(request, f'El proceso ha fallado: {e}')
        if request.POST.get('copias'):
            form = CopiasForm(request.POST, instance=config())
            if form.is_valid():
                _guardar_config(request, form, 'Copias de seguridad')
        return redirect('configuracion:procesos')
    ultimas = []
    for tipo, nombre in EjecucionProceso.Tipo.choices:
        ej = EjecucionProceso.objects.filter(tipo_proceso=tipo).first()
        if ej:
            ultimas.append((nombre, ej))
    from facturacion.models import Envio
    cola = Envio.objects.filter(estado__in=['EN_COLA', 'FALLIDO'], fecha_envio__gte=timezone.now() - timedelta(days=7)).count()
    return render(request, 'configuracion/procesos.html', {
        'ultimas': ultimas, 'historial': EjecucionProceso.objects.all()[:30], 'copias': CopiaSeguridad.objects.all()[:10],
        'cfg': config(), 'form': CopiasForm(instance=config()), 'cola': cola, 'clave': 'procesos'})


__all__ = ['Decimal', 'en_segundo_plano']
