"""Etiquetas y filtros de plantilla comunes (formato de importes, iconos, estados…)."""
import unicodedata

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from nucleo import dinero, fechas

register = template.Library()

ICONOS = {
    'inicio': '<path d="M3 9.5 10 3.5l7 6V17a1 1 0 0 1-1 1h-4v-5H8v5H4a1 1 0 0 1-1-1z"/>',
    'clientes': '<circle cx="10" cy="7" r="3.5"/><path d="M3.5 17.5c0-3.6 2.9-5.5 6.5-5.5s6.5 1.9 6.5 5.5"/>',
    'facturas': '<path d="M5 2.5h7l3.5 3.5v11.5h-10.5z"/><path d="M8 9.5h5M8 12.5h5M8 6.5h2"/>',
    'aprobaciones': '<circle cx="10" cy="10" r="7.5"/><path d="M6.8 10.2l2.2 2.3 4.3-4.6"/>',
    'cobros': '<rect x="2.5" y="4.5" width="15" height="11" rx="2"/><path d="M2.5 8.5h15M5.5 12.5h3"/>',
    'informes': '<path d="M3 17h14M6 14V9M10 14V5M14 14v-3"/>',
    'config': '<circle cx="10" cy="10" r="2.6"/><path d="M10 2.5v2.2M10 15.3v2.2M2.5 10h2.2M15.3 10h2.2M4.7 4.7l1.6 1.6M13.7 13.7l1.6 1.6M4.7 15.3l1.6-1.6M13.7 6.3l1.6-1.6"/>',
    'buscar': '<circle cx="9" cy="9" r="5.5"/><path d="M13 13l4 4"/>',
    'campana': '<path d="M5 14V9a5 5 0 0 1 10 0v5l1.5 1.5h-13z"/><path d="M8.5 17.5a1.5 1.5 0 0 0 3 0"/>',
    'salir': '<path d="M8 3.5H4.5v13H8M12 6.5l3.5 3.5-3.5 3.5M15.5 10H8"/>',
    'chevron': '<path d="M6 8l4 4 4-4"/>',
    'derecha': '<path d="M8 5l5 5-5 5"/>',
    'izquierda': '<path d="M12 5l-5 5 5 5"/>',
    'descarga': '<path d="M10 3.5v9M6.5 9l3.5 3.5L13.5 9M4 16.5h12"/>',
    'mas': '<path d="M10 4v12M4 10h12"/>',
    'estrella': '<path d="M10 2.8l2.2 4.6 5 .6-3.7 3.4 1 5-4.5-2.6-4.5 2.6 1-5L2.8 8l5-.6z"/>',
    'aviso': '<path d="M10 3l8 14H2z"/><path d="M10 8.5v4M10 14.8v.2"/>',
    'candado': '<rect x="4.5" y="9" width="11" height="8" rx="1.5"/><path d="M7 9V6.5a3 3 0 0 1 6 0V9"/>',
    'subir': '<path d="M10 13V4M6.5 7.5 10 4l3.5 3.5M4 16.5h12"/>',
    'check': '<path d="M5 10.5l3 3 7-7"/>',
    'cruz': '<path d="M5.5 5.5l9 9M14.5 5.5l-9 9"/>',
    'mail': '<rect x="2.5" y="4.5" width="15" height="11" rx="2"/><path d="M3 5.5l7 5.5 7-5.5"/>',
    'telefono': '<rect x="6" y="2.5" width="8" height="15" rx="2"/><path d="M9 15h2"/>',
    'reloj': '<circle cx="10" cy="10" r="7.5"/><path d="M10 6v4.5l3 2"/>',
    'alerta': '<circle cx="10" cy="10" r="7.5"/><path d="M10 6v5M10 13.8v.2"/>',
    'filtro': '<path d="M3 5h14M6 10h8M8.5 15h3"/>',
    'clip': '<path d="M15 9.5l-5.5 5.5a3.2 3.2 0 0 1-4.5-4.5l6-6a2.1 2.1 0 0 1 3 3l-6 6a1 1 0 0 1-1.5-1.5L12 6.5"/>',
    'calendario': '<rect x="3" y="4.5" width="14" height="12.5" rx="2"/><path d="M3 8.5h14M7 2.5v4M13 2.5v4"/>',
    'escudo': '<path d="M10 2.5l6 2.5v4.5c0 4-2.6 6.6-6 8-3.4-1.4-6-4-6-8V5z"/>',
    'nube': '<path d="M6 15.5h8.5a3.5 3.5 0 0 0 .4-7A5 5 0 0 0 5.3 9.6 3 3 0 0 0 6 15.5z"/>',
    'edificio': '<path d="M4 17.5V4.5l7-2v15M11 7.5l5 1.5v8.5M2.5 17.5h15M7 7h1M7 10h1M7 13h1"/>',
    'mensaje': '<path d="M3.5 4.5h13v9h-8l-3.5 3v-3h-1.5z"/>',
    'usuario_mas': '<circle cx="8" cy="7" r="3.2"/><path d="M2.5 17c0-3.2 2.5-5 5.5-5s5.5 1.8 5.5 5M15.5 6v5M13 8.5h5"/>',
    'menu': '<path d="M3 5.5h14M3 10h14M3 14.5h14"/>',
    'papelera': '<path d="M4 6h12M8 6V4h4v2M5.5 6l1 11h7l1-11"/>',
    'editar': '<path d="M13.5 3.5l3 3-9 9H4.5v-3z"/>',
    'deshacer': '<path d="M7 5L3.5 8.5 7 12M3.5 8.5H12a4.5 4.5 0 0 1 0 9H9"/>',
    'play': '<path d="M6 4l10 6-10 6z"/>',
}

SIMBOLO = ('<path d="M26.5668 27.6328C29.8871 25.3864 34.2172 24.4368 37.9684 25.4419L44.5259 14.084C38.9288 12.5842 32.0427 15.4365 29.1454 20.4548L27.8339 22.7264L25.2109 27.2695L26.5668 27.6328Z"/>'
           '<path d="M27.332 16.5685C23.7292 14.8162 20.7436 11.541 19.7384 7.78982H6.63507C8.13481 13.387 14.0439 17.9243 19.8333 17.9243H22.454H27.6953L27.332 16.5685Z"/>'
           '<path d="M17.3864 21.4359C17.6702 25.4322 16.3267 29.6554 13.5806 32.4015L20.1323 43.7493C24.2297 39.6519 25.2046 32.2659 22.3099 27.2521L20.9996 24.9825L18.3789 20.4434L17.3864 21.4359Z"/>')

# Color de cada estado, como en el diseño de Penpot
COLORES = {
    'verde': ['Pagada', 'Activa', 'Activo', 'Aprobada', 'Aceptado', 'Conectado', 'Enviado', 'Cerrado', 'Correcto', 'Válido',
              'Resuelta', 'Entregado', 'Completada', 'Listo', 'Emitida y enviada'],
    'ambar': ['Pendiente', 'Pausada', 'Media', 'Por conciliar', 'Abierto', 'Programado', 'Invitado', 'Revisar', 'Baja solicitada',
              'Pendiente de aprobación', 'Diferencia pendiente', 'Procesando', 'Generando', 'Completada con errores', 'En cola',
              'Reintentado'],
    'rojo': ['Vencida', 'Alta', 'Rechazada', 'Rechazado', 'Error', 'Desactivado', 'Duplicado', 'Fallido', 'Fallida', 'Incobrable',
             'Bloqueado', 'Eliminado'],
    'azul': ['En disputa', 'Programada', 'Abierta', 'Emitida', 'Enviado al cliente', 'Superadministrador', 'Administrador'],
    'gris': ['Borrador', 'Sin asignar', 'Baja', 'Omitido', 'No conectado', 'Anulada', 'Inactivo', 'Rectificada', 'Cancelada',
             'Sin suscripción', 'Usuario', 'Leída', 'Atendida'],
}
_COLOR = {texto: color for color, textos in COLORES.items() for texto in textos}


@register.filter
def euros(valor, moneda='EUR'):
    if valor is None or valor == '':
        return '—'
    return dinero.formato_importe(valor, moneda or 'EUR')


@register.filter
def euros0(valor, moneda='EUR'):
    if valor is None or valor == '':
        return '—'
    return dinero.formato_importe(valor, moneda or 'EUR', decimales=0)


@register.filter
def num(valor, decimales=2):
    return dinero.formato_numero(valor, int(decimales))


@register.filter
def pct(valor):
    if valor is None:
        return '—'
    return f'{dinero.formato_numero(valor, 0)} %'


@register.filter
def fecha(valor):
    return valor.strftime('%d/%m/%Y') if valor else '—'


@register.filter
def fecha_corta(valor):
    if not valor:
        return '—'
    if hasattr(valor, 'hour'):
        valor = fechas.timezone.localtime(valor)
    return f'{valor.day} {fechas.MESES_CORTOS[valor.month - 1]}'


@register.filter
def fecha_larga(valor):
    return fechas.fecha_larga(valor) if valor else '—'


@register.filter
def hora(valor):
    return fechas.timezone.localtime(valor).strftime('%H:%M') if valor else ''


@register.filter
def hace(valor):
    return fechas.hace(valor)


@register.filter
def color_estado(texto):
    return _COLOR.get(str(texto), 'gris')


@register.simple_tag
def pill(texto, color=None):
    return format_html('<span class="pill {}">{}</span>', color or _COLOR.get(str(texto), 'gris'), texto)


@register.simple_tag
def icono(nombre, tam=20, clase=''):
    return mark_safe(f'<svg class="icono {clase}" width="{tam}" height="{tam}" viewBox="0 0 20 20" fill="none" stroke="currentColor" '
                     f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONOS.get(nombre, "")}</svg>')


@register.simple_tag
def simbolo(tam=30, color='#1976fe', clase=''):
    return mark_safe(f'<svg class="{clase}" width="{tam}" height="{tam}" viewBox="0 0 48 48" fill="{color}" aria-hidden="true">{SIMBOLO}</svg>')


@register.simple_tag
def avatar(nombre, tam=28, clase=''):
    # Sin partículas ni tildes: «Francisco de la Torre» -> FT, «Álvaro Nieto» -> AN
    partes = [p for p in str(nombre).split() if p[:1].isalpha() and p.lower() not in ('de', 'del', 'la', 'las', 'los', 'y')]
    ini = unicodedata.normalize('NFKD', ''.join(p[0] for p in partes[:2])).encode('ascii', 'ignore').decode().upper() or '?'
    tono = sum(ord(c) for c in ini) % 4
    return format_html('<span class="avatar tono{} {}" style="--tam:{}px" aria-hidden="true">{}</span>', tono, clase, tam, ini)


@register.simple_tag(takes_context=True)
def con_param(context, **kwargs):
    """Devuelve la query string actual cambiando los parámetros indicados."""
    q = context['request'].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ''):
            q.pop(k, None)
        else:
            q[k] = v
    return '?' + q.urlencode() if q else '?'


@register.filter
def get(dic, clave):
    try:
        return dic.get(clave)
    except AttributeError:
        return None


@register.filter
def esta_en(valor, lista):
    return str(valor) in [str(x) for x in (lista or [])]


@register.filter
def restar(a, b):
    return (a or 0) - (b or 0)


@register.filter
def tamano(bytes_):
    b = bytes_ or 0
    if b > 1024 * 1024:
        return f'{dinero.formato_numero(b / 1024 / 1024, 1)} MB'
    return f'{max(1, round(b / 1024))} KB'


@register.simple_tag(takes_context=True)
def descarga(context, tipo, pk, inline=False):
    """Enlace firmado y caducable para descargar un documento (NFR16)."""
    from nucleo.descargas import enlace
    return enlace(context['request'].user, tipo, pk, inline)


@register.filter
def numcorto(valor):
    """1 -> '1'; 2.5 -> '2,50'; 1090 -> '1090' (para campos editables, sin separador de miles)."""
    if valor is None or valor == '':
        return ''
    v = dinero.a_decimal(valor)
    if v == v.to_integral_value():
        return str(int(v))
    return f'{v:.2f}'.replace('.', ',')
