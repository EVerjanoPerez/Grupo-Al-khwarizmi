"""
Patrón Adapter (Bloque 5, IPasarela): la conciliación consulta movimientos y verifica webhooks a
través de esta interfaz, sin saber si detrás está Stripe, Revolut o un banco (FR42, NFR6).

Cada adaptador traduce el formato del proveedor a objetos Cobro del sistema (todavía sin guardar:
registrar_movimiento() los guarda una sola vez aunque el evento llegue repetido) y lee sus
credenciales de su ConexionPasarela. Los cobros manuales (origen MANUAL, CU-12) no pasan por aquí.

Las dos pasarelas son simuladas: en el entorno SANDBOX los movimientos se generan a partir de las
facturas abiertas para poder probar la conciliación automática y la manual.
"""
import hashlib
import hmac
import json
import random
from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from nucleo.cifrado import descifrar
from nucleo.fechas import hoy


class IPasarela(ABC):
    proveedor = ''
    medio = ''

    def __init__(self, conexion=None):
        self.conexion = conexion

    @abstractmethod
    def consultar_movimientos(self, desde=None):
        """Devuelve los cobros (sin guardar) recibidos desde una fecha."""

    @abstractmethod
    def probar_conexion(self):
        """Devuelve (correcto, mensaje)."""

    def secreto_webhook(self):
        if self.conexion and self.conexion.webhook_secret_cifrado:
            return descifrar(self.conexion.webhook_secret_cifrado)
        return settings.WEBHOOK_SECRETO_DEFECTO

    def verificar_firma_webhook(self, cuerpo: bytes, firma: str):
        esperada = hmac.new(self.secreto_webhook().encode(), cuerpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperada, (firma or '').strip())

    def firmar(self, cuerpo: bytes):
        return hmac.new(self.secreto_webhook().encode(), cuerpo, hashlib.sha256).hexdigest()

    def nuevo_cobro(self, referencia, importe, fecha, moneda='EUR', concepto='', pagador=''):
        """Traduce un pago del proveedor a un Cobro del sistema (sin guardar)."""
        from .models import Cobro
        return Cobro(referencia_externa=referencia, origen=self.proveedor, fecha_cobro=fecha, importe=importe,
                     moneda=moneda, concepto=concepto, pagador=pagador, medio=self.medio)

    def cobro_desde_evento(self, cuerpo: bytes):
        datos = json.loads(cuerpo.decode('utf-8'))
        objeto = datos.get('data', {}).get('object', datos)
        return self.nuevo_cobro(str(objeto['id']), (Decimal(str(objeto['amount'])) / 100).quantize(Decimal('0.01')),
                                date.fromtimestamp(int(objeto.get('created', timezone.now().timestamp()))),
                                str(objeto.get('currency', 'eur')).upper(), objeto.get('description', ''),
                                objeto.get('payer', ''))

    # --- solo en el entorno de pruebas -------------------------------------------------------
    def simular_movimientos(self, facturas, n=3):
        """Genera pagos de prueba: uno que cuadra con su referencia, uno con importe distinto y otro
        sin referencia. Así se ve la conciliación automática y la manual."""
        azar = random.Random()
        facturas = list(facturas)
        azar.shuffle(facturas)
        cobros = []
        for i, f in enumerate(facturas[:n]):
            pendiente = f.pendiente
            caso = i % 3
            importe = pendiente if caso != 1 else (pendiente - Decimal(azar.choice([5, 10, 12]))).quantize(Decimal('0.01'))
            concepto = f'Pago {f.numero_completo}' if caso != 2 else 'Pago cuota'
            cobros.append(self.nuevo_cobro(self.nueva_referencia(azar), max(importe, Decimal('1.00')), hoy(),
                                           f.moneda, concepto, f.cliente.razon_social))
        return cobros


class StripeAdapter(IPasarela):
    proveedor = 'STRIPE'
    medio = 'Tarjeta'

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
    medio = 'Transferencia'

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
    """Adaptador del proveedor con sus credenciales. Desde una conexión: conexion.obtener_adaptador()."""
    if conexion is None:
        from configuracion.models import ConexionPasarela
        conexion = ConexionPasarela.objects.filter(proveedor=proveedor).first()
    return _ADAPTADORES[proveedor](conexion)
