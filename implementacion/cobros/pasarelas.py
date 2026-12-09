"""
Patrón Adapter (Bloque 5, IPasarela): la conciliación consulta movimientos y verifica webhooks a
través de esta interfaz, sin saber si detrás está Stripe, Revolut o un banco (FR42, NFR6).

Las dos pasarelas son simuladas: en el entorno SANDBOX los movimientos se generan a partir de las
facturas abiertas para poder probar la conciliación automática y la manual.
"""
import hashlib
import hmac
import json
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from nucleo.cifrado import descifrar
from nucleo.fechas import hoy


@dataclass
class Movimiento:
    referencia: str
    importe: Decimal
    fecha: date
    moneda: str = 'EUR'
    concepto: str = ''
    pagador: str = ''
    origen: str = 'STRIPE'
    extra: dict = field(default_factory=dict)


class IPasarela(ABC):
    proveedor = ''

    def __init__(self, conexion=None):
        self.conexion = conexion

    @abstractmethod
    def consultar_movimientos(self, desde=None):
        """Devuelve los movimientos recibidos desde una fecha."""

    @abstractmethod
    def probar_conexion(self):
        """Devuelve (correcto, mensaje)."""

    def secreto_webhook(self):
        if self.conexion and self.conexion.webhook_secret_cifrado:
            return descifrar(self.conexion.webhook_secret_cifrado)
        return settings.WEBHOOK_SECRETO_DEFECTO

    def verificar_firma(self, cuerpo: bytes, firma: str):
        esperada = hmac.new(self.secreto_webhook().encode(), cuerpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperada, (firma or '').strip())

    def firmar(self, cuerpo: bytes):
        return hmac.new(self.secreto_webhook().encode(), cuerpo, hashlib.sha256).hexdigest()

    def movimiento_desde_evento(self, cuerpo: bytes):
        datos = json.loads(cuerpo.decode('utf-8'))
        objeto = datos.get('data', {}).get('object', datos)
        return Movimiento(referencia=str(objeto['id']), importe=(Decimal(str(objeto['amount'])) / 100).quantize(Decimal('0.01')),
                          fecha=date.fromtimestamp(int(objeto.get('created', timezone.now().timestamp()))),
                          moneda=str(objeto.get('currency', 'eur')).upper(), concepto=objeto.get('description', ''),
                          pagador=objeto.get('payer', ''), origen=self.proveedor)

    # --- solo en el entorno de pruebas -------------------------------------------------------
    def simular_movimientos(self, facturas, n=3):
        """Genera pagos de prueba: uno que cuadra con su referencia, uno con importe distinto y otro
        sin referencia. Así se ve la conciliación automática y la manual."""
        azar = random.Random()
        facturas = list(facturas)
        azar.shuffle(facturas)
        movimientos = []
        for i, f in enumerate(facturas[:n]):
            pendiente = f.pendiente
            caso = i % 3
            importe = pendiente if caso != 1 else (pendiente - Decimal(azar.choice([5, 10, 12]))).quantize(Decimal('0.01'))
            concepto = f'Pago {f.numero_completo}' if caso != 2 else 'Pago cuota'
            movimientos.append(Movimiento(referencia=self.nueva_referencia(azar), importe=max(importe, Decimal('1.00')), fecha=hoy(),
                                          moneda=f.moneda, concepto=concepto, pagador=f.cliente.razon_social, origen=self.proveedor))
        return movimientos


class StripeAdapter(IPasarela):
    proveedor = 'STRIPE'

    def nueva_referencia(self, azar):
        return 'pi_' + ''.join(azar.choice('ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789') for _ in range(14))

    def consultar_movimientos(self, desde=None):
        # En SANDBOX no hay API real que consultar: los cobros llegan por el webhook o se simulan
        # desde la aplicación. Un adaptador real llamaría aquí a la API de Stripe.
        return []

    def probar_conexion(self):
        if not self.conexion or not self.conexion.api_key_cifrada:
            return False, 'Falta la clave secreta.'
        clave = descifrar(self.conexion.api_key_cifrada)
        if not clave.startswith(('sk_test_', 'sk_live_')):
            return False, 'La clave secreta de Stripe debe empezar por sk_test_ o sk_live_.'
        return True, 'Conexión correcta con Stripe (entorno de pruebas simulado).'


class RevolutAdapter(IPasarela):
    proveedor = 'REVOLUT'

    def nueva_referencia(self, azar):
        return f'TRF-{azar.randint(10000, 99999)}'

    def consultar_movimientos(self, desde=None):
        return []

    def probar_conexion(self):
        if not self.conexion or not self.conexion.api_key_cifrada:
            return False, 'Falta el token de acceso.'
        if len(descifrar(self.conexion.api_key_cifrada)) < 12:
            return False, 'El token de acceso de Revolut no es válido.'
        return True, 'Conexión correcta con Revolut (simulado).'


_ADAPTADORES = {'STRIPE': StripeAdapter, 'REVOLUT': RevolutAdapter}


def obtener_pasarela(proveedor, conexion=None) -> IPasarela:
    if conexion is None:
        from configuracion.models import ConexionPasarela
        conexion = ConexionPasarela.objects.filter(proveedor=proveedor).first()
    return _ADAPTADORES[proveedor](conexion)
