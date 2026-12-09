"""Descargas protegidas (NFR16): los documentos no tienen URL pública ni adivinable. Cada enlace va
firmado, caduca a los 10 minutos y está ligado al usuario que lo pidió; al usarlo se vuelven a
comprobar sus permisos."""
from django.core import signing
from django.urls import reverse

SAL = 'turbineh.descarga'
CADUCIDAD = 10 * 60


def enlace(usuario, tipo, pk, inline=False):
    firma = signing.dumps({'t': tipo, 'id': pk, 'u': usuario.pk, 'i': int(inline)}, salt=SAL, compress=True)
    return reverse('nucleo:descargar', args=[firma])


def leer(firma):
    return signing.loads(firma, salt=SAL, max_age=CADUCIDAD)
