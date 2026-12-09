"""
Cifrado de las claves de las pasarelas de cobro (CONEXION_PASARELA, NFR17).

Se usa solo la biblioteca estándar: flujo de claves derivado con HMAC-SHA256 (modo contador)
y autenticación del texto cifrado (encrypt-then-MAC). La clave maestra se lee de la variable de
entorno TURBINEH_CLAVE_CIFRADO; nunca está en el repositorio.
"""
import base64
import hashlib
import hmac
import os

from django.conf import settings


def _clave(uso):
    return hashlib.sha256(f'{uso}:{settings.CLAVE_CIFRADO}'.encode()).digest()


def _flujo(nonce, longitud):
    k = _clave('cifrar')
    salida, contador = b'', 0
    while len(salida) < longitud:
        salida += hmac.new(k, nonce + contador.to_bytes(8, 'big'), hashlib.sha256).digest()
        contador += 1
    return salida[:longitud]


def cifrar(texto):
    if not texto:
        return ''
    datos = texto.encode('utf-8')
    nonce = os.urandom(16)
    cifrado = bytes(a ^ b for a, b in zip(datos, _flujo(nonce, len(datos))))
    mac = hmac.new(_clave('mac'), nonce + cifrado, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + mac + cifrado).decode()


def descifrar(token):
    if not token:
        return ''
    crudo = base64.urlsafe_b64decode(token.encode())
    nonce, mac, cifrado = crudo[:16], crudo[16:48], crudo[48:]
    esperado = hmac.new(_clave('mac'), nonce + cifrado, hashlib.sha256).digest()
    if not hmac.compare_digest(mac, esperado):
        raise ValueError('La clave cifrada no es válida o se cifró con otra clave maestra.')
    return bytes(a ^ b for a, b in zip(cifrado, _flujo(nonce, len(cifrado)))).decode('utf-8')


def enmascarar(texto, visibles=3):
    """'sk_test_abcdef123' -> 'sk_test_••••••••••123' (las claves nunca se muestran completas)."""
    if not texto:
        return ''
    prefijo = texto[:8] if texto.startswith(('sk_', 'pk_', 'rk_')) else texto[:2]
    return f'{prefijo}••••••••••{texto[-visibles:]}'
