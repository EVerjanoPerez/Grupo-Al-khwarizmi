"""Datos mínimos para los tests (no se usan en producción)."""
from datetime import date
from decimal import Decimal

from clientes.models import Cliente, ContactoCliente, Suscripcion
from configuracion.models import ConfiguracionSistema, Impuesto, TarifaRango
from usuarios.models import Usuario


def preparar():
    ConfiguracionSistema.obtener_instancia()
    Impuesto.objects.create(nombre='IVA general', porcentaje=21)
    tarifas = {n: TarifaRango.objects.create(nombre=n, facturacion_minima=mn, facturacion_maxima=mx, cuota_mensual=c)
               for n, mn, mx, c in [('A', 0, 60000, 59), ('B', 60000, 120000, 89), ('C', 120000, None, 119)]}
    usuarios = {
        'super': Usuario.objects.create_user('super@turbineh.com', 'Sara Super', 'ClaveSegura2026', rol='SUPERADMIN'),
        'admin': Usuario.objects.create_user('admin@turbineh.com', 'Ana Admin', 'ClaveSegura2026', rol='ADMIN'),
        'admin2': Usuario.objects.create_user('admin2@turbineh.com', 'Jorge Admin', 'ClaveSegura2026', rol='ADMIN'),
        'usuario': Usuario.objects.create_user('user@turbineh.com', 'Carlos Usuario', 'ClaveSegura2026', rol='USUARIO'),
        'otro': Usuario.objects.create_user('otro@turbineh.com', 'Otra Usuaria', 'ClaveSegura2026', rol='USUARIO'),
    }
    return tarifas, usuarios


def cliente(tarifa, responsable, nombre='Panadería Prueba S.L.', nif='B12345674', email='facturas@prueba.es', **extra):
    c = Cliente.objects.create(razon_social=nombre, nif=nif, direccion_fiscal='C/ Mayor 1', codigo_postal='28001', ciudad='Madrid',
                               sector='Alimentación', tarifa_rango=tarifa, responsable=responsable, **extra)
    ContactoCliente.objects.create(cliente=c, nombre='María Prueba', email=email, funcion='FACTURACION')
    return c


def suscripcion(c, inicio=date(2026, 1, 1), **extra):
    datos = {'estado': 'ACTIVA', 'prorrata_emitida': True, **extra}
    return Suscripcion.objects.create(cliente=c, cuota_mensual=c.tarifa_rango.cuota_mensual, fecha_inicio=inicio, **datos)


def lineas(*importes, iva=21):
    return [{'concepto': f'Concepto {i}', 'cantidad': Decimal(1), 'precio_unitario': Decimal(str(p)), 'porcentaje_descuento': Decimal(0),
             'porcentaje_impuesto': Decimal(iva)} for i, p in enumerate(importes)]
