"""Servicios de usuarios: notificaciones internas, menciones, sesiones e invitaciones."""
import re

from django.contrib.auth.tokens import default_token_generator
from django.contrib.sessions.models import Session
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from nucleo.mensajeria import obtener_mensajeria

from .models import Notificacion, Usuario


def notificar(usuario, mensaje, categoria='SISTEMA', prioridad='MEDIA', detalle='', elemento=None):
    """Envía una notificación interna y, según las preferencias del usuario (FR46.2), también por
    email o WhatsApp. Las de prioridad alta siempre llegan a la app."""
    if usuario is None or not usuario.activo:
        return None
    canales = usuario.canales_para(categoria)
    tipo, ident = elemento if elemento else ('', None)
    noti = None
    if 'INTERNO' in canales or prioridad == 'ALTA':
        noti = Notificacion.objects.create(usuario=usuario, mensaje=mensaje[:255], detalle=detalle[:255], categoria=categoria,
                                           prioridad=prioridad, tipo_elemento=tipo, id_elemento=ident)
    texto = f'{mensaje}\n{detalle}'.strip()
    if 'EMAIL' in canales:
        obtener_mensajeria('EMAIL').enviar(usuario.correo_corporativo, f'[TurbineH] {mensaje}', texto)
    if 'WHATSAPP' in canales and usuario.telefono:
        obtener_mensajeria('WHATSAPP').enviar(usuario.telefono, '', texto)
    return noti


def admins():
    return Usuario.objects.filter(activo=True, rol__in=['ADMIN', 'SUPERADMIN'])


def notificar_admins(mensaje, **kw):
    for u in admins():
        notificar(u, mensaje, **kw)


def notificar_superadmins(mensaje, **kw):
    for u in Usuario.objects.filter(activo=True, rol='SUPERADMIN'):
        notificar(u, mensaje, categoria=kw.pop('categoria', 'SISTEMA'), **kw)


def usuarios_mencionados(texto):
    """Busca menciones «@Nombre Apellido» o «@nombre» de usuarios activos."""
    encontrados = []
    if '@' not in (texto or ''):
        return encontrados
    for u in Usuario.objects.filter(activo=True):
        for forma in (u.nombre, u.nombre_corto):
            if re.search(r'@' + re.escape(forma) + r'\b', texto, re.IGNORECASE):
                encontrados.append(u)
                break
    return encontrados


def procesar_menciones(comentario, autor, sobre, elemento):
    """Las menciones de un comentario notifican al usuario mencionado (FR49)."""
    for u in usuarios_mencionados(comentario.texto):
        if u == autor or (comentario.restringido_solo_admin and not u.es_admin):
            continue
        notificar(u, f'{autor.nombre} te ha mencionado', categoria='MENCION', detalle=sobre, elemento=elemento)


def invalidar_sesiones(usuario):
    """Al desactivar un usuario se cierran todas sus sesiones (FR2.1)."""
    cerradas = 0
    for s in Session.objects.filter(expire_date__gt=timezone.now()):
        if str(s.get_decoded().get('_auth_user_id')) == str(usuario.pk):
            s.delete()
            cerradas += 1
    return cerradas


def enlace_contrasena(request, usuario):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    return request.build_absolute_uri(reverse('usuarios:nueva_contrasena', args=[uid, token]))


def enviar_enlace_contrasena(request, usuario, tipo='RECUPERACION_PASSWORD', servicio=None):
    """Envía el enlace (que caduca) para crear o recuperar la contraseña (FR1, FR2)."""
    from configuracion.servicios import obtener_plantilla, pie_soporte, renderizar, valores_soporte
    plantilla = obtener_plantilla(tipo, usuario.idioma)
    valores = {'nombre': usuario.nombre_corto, 'enlace': enlace_contrasena(request, usuario), **valores_soporte()}
    if plantilla:
        asunto, _, _ = renderizar(plantilla.asunto, valores)
        cuerpo, _, _ = renderizar(plantilla.cuerpo, valores)
    else:
        asunto, cuerpo = 'Tu acceso a TurbineH', f'Hola {valores["nombre"]}: entra en {valores["enlace"]}'
    servicio = servicio or obtener_mensajeria('EMAIL')
    return servicio.enviar(usuario.correo_corporativo, asunto, cuerpo + pie_soporte(usuario.idioma))
