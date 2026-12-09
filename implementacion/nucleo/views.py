import mimetypes

from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import render

from . import descargas
from .permisos import factura_o_404, presupuesto_o_404, puede_ver_adjunto


def descargar(request, firma):
    """Sirve un documento a partir de un enlace firmado y caducable (NFR16)."""
    try:
        datos = descargas.leer(firma)
    except signing.SignatureExpired:
        return render(request, 'error.html', {'codigo': 410, 'titulo': 'El enlace ha caducado',
                                              'texto': 'Por seguridad, los enlaces de descarga duran 10 minutos. Vuelve a la página y descárgalo de nuevo.'},
                      status=410)
    except signing.BadSignature:
        raise Http404('Enlace no válido')
    if datos['u'] != request.user.pk:
        raise PermissionDenied('Este enlace pertenece a otra persona.')
    usuario, tipo, pk = request.user, datos['t'], datos['id']
    nombre, contenido = _documento(usuario, tipo, pk)
    tipo_mime = mimetypes.guess_type(nombre)[0] or 'application/octet-stream'
    respuesta = HttpResponse(contenido, content_type=tipo_mime)
    disposicion = 'inline' if datos.get('i') else 'attachment'
    respuesta['Content-Disposition'] = f'{disposicion}; filename="{nombre}"'
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta


def _leer(campo):
    with campo.open('rb') as fh:
        return fh.read()


def _documento(usuario, tipo, pk):
    from facturacion.pdf import generar_pdf
    from facturacion.servicios import leer_pdf
    if tipo == 'factura':
        f = factura_o_404(usuario, pk)
        return f'{f.numero_completo}.pdf', leer_pdf(f)
    if tipo == 'presupuesto':
        p = presupuesto_o_404(usuario, pk)
        return f'{p.numero_completo}.pdf', generar_pdf(p, es_presupuesto=True)
    if tipo == 'evidencia':
        p = presupuesto_o_404(usuario, pk)
        if not p.evidencia:
            raise Http404
        return p.evidencia.name.rsplit('/', 1)[-1], _leer(p.evidencia)
    if tipo == 'adjunto':
        from usuarios.models import DocumentoAdjunto
        adj = DocumentoAdjunto.objects.filter(pk=pk).first()
        if not adj or not puede_ver_adjunto(usuario, adj):
            raise Http404
        return adj.nombre_archivo, _leer(adj.archivo)
    if tipo == 'justificante':
        from cobros.models import Cobro
        c = Cobro.objects.filter(pk=pk).select_related('factura').first()
        if not c or not c.justificante:
            raise Http404
        if c.factura_id:
            factura_o_404(usuario, c.factura_id)
        elif not usuario.es_admin:
            raise Http404
        return c.justificante.name.rsplit('/', 1)[-1], _leer(c.justificante)
    if tipo == 'informe':
        from informes.models import Informe
        inf = Informe.objects.filter(pk=pk).first()
        if not inf or not inf.archivo or (inf.usuario_id != usuario.pk and not usuario.es_admin):
            raise Http404
        return inf.archivo.name.rsplit('/', 1)[-1], _leer(inf.archivo)
    if tipo == 'copia':
        from configuracion.models import CopiaSeguridad
        from configuracion.procesos import carpeta_copias
        if not usuario.es_superadmin:
            raise PermissionDenied
        c = CopiaSeguridad.objects.filter(pk=pk).first()
        ruta = carpeta_copias() / c.ruta_archivo if c else None
        if not ruta or not ruta.exists():
            raise Http404
        return c.ruta_archivo, ruta.read_bytes()
    if tipo == 'logo':
        from configuracion.servicios import config
        cfg = config()
        if not cfg.logo:
            raise Http404
        return cfg.logo.name.rsplit('/', 1)[-1], _leer(cfg.logo)
    raise Http404


def error_403(request, exception=None):
    texto = str(exception) if exception and str(exception) else 'No tienes permiso para ver esta página.'
    return render(request, 'error.html', {'codigo': 403, 'titulo': 'No tienes acceso', 'texto': texto}, status=403)


def error_404(request, exception=None):
    return render(request, 'error.html', {'codigo': 404, 'titulo': 'No encontramos esta página',
                                          'texto': 'Puede que el elemento no exista o que no tengas permiso para verlo.'}, status=404)


def error_500(request):
    return render(request, 'error.html', {'codigo': 500, 'titulo': 'Algo ha fallado',
                                          'texto': 'Ha ocurrido un error inesperado. Si el problema sigue, escribe a soporte.'}, status=500)
