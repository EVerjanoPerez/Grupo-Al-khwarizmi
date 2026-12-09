from django.urls import reverse

MENU = [
    ('inicio', 'Inicio', 'usuarios:inicio', 'inicio', None),
    ('clientes', 'Clientes', 'clientes:lista', 'clientes', None),
    ('facturas', 'Facturas y presupuestos', 'facturacion:lista', 'facturas', None),
    ('aprobaciones', 'Aprobaciones', 'facturacion:aprobaciones', 'aprobaciones', None),
    ('cobros', 'Cobros e incidencias', 'cobros:panel', 'cobros', None),
    ('informes', 'Informes', 'informes:panel', 'informes', 'ADMIN'),
    ('config', 'Configuración', 'configuracion:inicio', 'config', 'ADMIN'),
]


def turbineh(request):
    usuario = getattr(request, 'user', None)
    from django.conf import settings
    base = {'version_estaticos': settings.VERSION_ESTATICOS}
    if not usuario or not usuario.is_authenticated:
        return base
    from facturacion.aprobaciones import pendientes_para
    from usuarios.models import Notificacion
    sin_leer = Notificacion.objects.filter(usuario=usuario, estado=Notificacion.Estado.NO_LEIDA).count()
    pendientes = pendientes_para(usuario).count()
    seccion = getattr(request, 'seccion', None)
    if seccion is None:
        ruta = request.path
        seccion = next((k for k, _, url, _, _ in reversed(MENU) if ruta.startswith(reverse(url)) and reverse(url) != '/'), 'inicio')
        if ruta.startswith('/presupuestos') or ruta.startswith('/facturas'):
            seccion = 'facturas'
        if ruta.startswith('/incidencias') or ruta.startswith('/cobros'):
            seccion = 'cobros'
    menu = [{'clave': k, 'texto': t, 'url': reverse(u), 'icono': i, 'badge': pendientes if k == 'aprobaciones' and pendientes else None}
            for k, t, u, i, rol in MENU if rol is None or usuario.es_admin]
    return {**base, 'menu': menu, 'seccion': seccion, 'notis_sin_leer': sin_leer, 'aprobaciones_pendientes': pendientes}
