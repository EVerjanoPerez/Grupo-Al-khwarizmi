"""Autorización centralizada (FR3, FR3.2): el servidor comprueba los permisos en cada petición.
Acceder por URL directa a un elemento no autorizado devuelve 404 (no se revela si existe)."""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import Http404


def requiere_admin(vista):
    @wraps(vista)
    def envoltorio(request, *args, **kwargs):
        if not request.user.es_admin:
            raise PermissionDenied('Esta sección es solo para administración.')
        return vista(request, *args, **kwargs)
    return envoltorio


def requiere_superadmin(vista):
    @wraps(vista)
    def envoltorio(request, *args, **kwargs):
        if not request.user.es_superadmin:
            raise PermissionDenied('Esta acción es solo para superadministración.')
        return vista(request, *args, **kwargs)
    return envoltorio


def requiere_gestion_usuarios(vista):
    @wraps(vista)
    def envoltorio(request, *args, **kwargs):
        u = request.user
        if not (u.es_superadmin or (u.es_admin and u.puede_gestionar_usuarios)):
            raise PermissionDenied('No tienes permiso para gestionar usuarios.')
        return vista(request, *args, **kwargs)
    return envoltorio


def cliente_o_404(usuario, pk, incluir_eliminados=False):
    from clientes.models import Cliente, clientes_visibles
    qs = clientes_visibles(usuario)
    if incluir_eliminados and usuario.es_admin:
        qs = Cliente.objects.all()
    try:
        return qs.get(pk=pk)
    except Cliente.DoesNotExist:
        raise Http404('Cliente no encontrado')


def factura_o_404(usuario, pk):
    from clientes.models import clientes_visibles
    from facturacion.models import Factura
    try:
        return Factura.objects.select_related('cliente').get(pk=pk, cliente__in=clientes_visibles(usuario))
    except Factura.DoesNotExist:
        raise Http404('Factura no encontrada')


def presupuesto_o_404(usuario, pk):
    from clientes.models import clientes_visibles
    from facturacion.models import Presupuesto
    try:
        return Presupuesto.objects.select_related('cliente').get(pk=pk, cliente__in=clientes_visibles(usuario))
    except Presupuesto.DoesNotExist:
        raise Http404('Presupuesto no encontrado')


def incidencia_o_404(usuario, pk):
    from clientes.models import clientes_visibles
    from cobros.models import Incidencia
    from django.db.models import Q
    qs = Incidencia.objects.select_related('cliente', 'factura', 'responsable')
    if not usuario.es_admin:
        qs = qs.filter(Q(cliente__in=clientes_visibles(usuario)) | Q(responsable=usuario))
    try:
        return qs.get(pk=pk)
    except Incidencia.DoesNotExist:
        raise Http404('Incidencia no encontrada')


def puede_ver_adjunto(usuario, adj):
    from clientes.models import clientes_visibles
    visibles = clientes_visibles(usuario)
    if adj.cliente_id:
        return visibles.filter(pk=adj.cliente_id).exists()
    if adj.factura_id:
        return visibles.filter(pk=adj.factura.cliente_id).exists()
    if adj.incidencia_id:
        try:
            incidencia_o_404(usuario, adj.incidencia_id)
            return True
        except Http404:
            return False
    return usuario.es_admin
