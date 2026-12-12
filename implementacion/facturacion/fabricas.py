"""
Patrón Factory Method (Bloque 4, IFabricaFactura): cada fábrica sabe crear e inicializar un tipo
de factura con sus reglas (puntual en CU-28, recurrente mensual en CU-06/CU-29, rectificativa
vinculada en CU-21). Quien genera facturas recibe la fábrica y solo llama a crear_factura(cliente),
sin conocer la clase concreta. Los datos propios de cada tipo (las líneas, el mes, la factura
original…) los recibe la fábrica al crearse.

Las cuotas de la tabla de rangos son precios finales con IVA incluido (89,00 € = 73,55 € + IVA).
"""
from abc import ABC, abstractmethod
from datetime import date, timedelta
from decimal import Decimal

from nucleo.dinero import CERO, a_decimal, calcular_linea, redondear
from nucleo.fechas import festivos_set, mes_clave, nombre_mes, primer_dia, siguiente_laborable, ultimo_dia

from .models import Factura, LineaFactura


def base_desde_total(total, tasa):
    """Base imponible tal que base + IVA(base) sea exactamente el total con IVA (sin perder céntimos)."""
    total, tasa = a_decimal(total), a_decimal(tasa)
    base = redondear(total / (1 + tasa / 100))
    for ajuste in (Decimal('0'), Decimal('-0.01'), Decimal('0.01'), Decimal('-0.02'), Decimal('0.02')):
        b = base + ajuste
        if calcular_linea(1, b, 0, tasa)[2] == total:
            return b
    return base


class IFabricaFactura(ABC):
    """Interfaz del Factory Method."""

    @abstractmethod
    def crear_factura(self, cliente):
        """Crea, guarda y devuelve la factura de este tipo para el cliente, con sus líneas."""


def _nueva_factura(cliente, tipo, usuario):
    """Factura sin guardar con los datos comunes a todos los tipos."""
    contacto = cliente.contacto_principal
    return Factura(cliente=cliente, tipo=tipo, moneda=cliente.moneda, creada_por=usuario,
                   idioma=contacto.idioma if contacto else cliente.idioma)


def _guardar(factura, lineas):
    """Guarda la factura con sus líneas (dicts con concepto, cantidad, precio_unitario…) y sus totales."""
    factura.save()
    for orden, linea in enumerate(lineas):
        LineaFactura.objects.create(factura=factura, orden=orden, **linea)
    factura.recalcular_totales()
    factura.save()
    return factura


class FabricaFacturaPuntual(IFabricaFactura):
    """Factura puntual en borrador con las líneas que indica el usuario (CU-28)."""

    def __init__(self, lineas=(), usuario=None, fecha=None, fecha_vencimiento=None, centro_coste='', notas='', **_):
        self.lineas, self.usuario = list(lineas), usuario
        self.fecha, self.fecha_vencimiento = fecha, fecha_vencimiento
        self.centro_coste, self.notas = centro_coste, notas

    def crear_factura(self, cliente):
        from configuracion.servicios import config
        factura = _nueva_factura(cliente, Factura.Tipo.PUNTUAL, self.usuario)
        factura.fecha = self.fecha or factura.fecha
        factura.fecha_vencimiento = self.fecha_vencimiento or (factura.fecha + timedelta(days=config().plazo_pago_defecto))
        factura.centro_coste = self.centro_coste
        factura.notas = self.notas
        return _guardar(factura, self.lineas)


class FabricaFacturaRecurrente(IFabricaFactura):
    """Factura mensual de una suscripción (CU-29). Si se indica `desde`, es la factura proporcional
    del primer mes (FR14.2): del día de alta a fin de mes (CU-06)."""

    def __init__(self, suscripcion, mes, desde=None, usuario=None, cuota=None):
        self.suscripcion, self.mes, self.desde = suscripcion, mes, desde
        self.usuario, self.cuota = usuario, cuota

    def crear_factura(self, cliente):
        from configuracion.servicios import config
        cfg, s, mes, desde = config(), self.suscripcion, self.mes, self.desde
        factura = _nueva_factura(cliente, Factura.Tipo.RECURRENTE, self.usuario)
        emision = desde or primer_dia(mes)
        factura.suscripcion = s
        factura.fecha = emision
        factura.mes_facturado = mes_clave(mes)
        dia = min(s.dia_vencimiento, ultimo_dia(mes).day)
        vence = date(mes.year, mes.month, dia)
        if desde and vence < desde + timedelta(days=cfg.plazo_pago_defecto - 1):
            vence = desde + timedelta(days=cfg.plazo_pago_defecto)
        factura.fecha_vencimiento = siguiente_laborable(vence, festivos_set())
        return _guardar(factura, self._lineas(factura, cfg))

    def _lineas(self, factura, cfg):
        s, mes, desde, idioma = self.suscripcion, self.mes, self.desde, factura.idioma
        cuota = s.cuota_para(mes) if self.cuota is None else self.cuota
        concepto = f'Cuota {s.plan} · {nombre_mes(mes, idioma)}'
        if desde:
            dias, cuota = s.prorrateo(desde)
            concepto = f'Cuota {s.plan} · del {desde.day} al {ultimo_dia(desde).day} de {nombre_mes(desde, idioma)} ({dias} días)'
        notas = []
        for exc in s.excepciones_vigentes(mes):
            if exc.tipo in ('DESCUENTO', 'PRECIO_PACTADO', 'MES_GRATIS'):
                cuota = exc.aplicar(cuota)
                notas.append(exc.descripcion)
        if notas:
            concepto += ' · ' + ', '.join(notas)
        tasa = cfg.impuesto_defecto
        return [{'concepto': concepto, 'cantidad': Decimal(1), 'precio_unitario': base_desde_total(cuota, tasa),
                 'porcentaje_descuento': CERO, 'porcentaje_impuesto': tasa}]


class FabricaFacturaRectificativa(IFabricaFactura):
    """Rectificativa vinculada a la original (CU-21, FR29): se crea en borrador copiando las líneas
    de la original; después se indican los cambios y el motivo."""

    def __init__(self, original, motivo='', usuario=None):
        self.original, self.motivo, self.usuario = original, motivo, usuario

    def crear_factura(self, cliente):
        from configuracion.servicios import config
        original = self.original
        factura = _nueva_factura(cliente, Factura.Tipo.RECTIFICATIVA, self.usuario)
        factura.factura_original = original
        factura.suscripcion = original.suscripcion
        factura.moneda = original.moneda
        factura.idioma = original.idioma
        factura.centro_coste = original.centro_coste
        factura.motivo = self.motivo
        factura.fecha_vencimiento = factura.fecha + timedelta(days=config().plazo_pago_defecto)
        lineas = [{'producto': l.producto, 'concepto': l.concepto, 'cantidad': l.cantidad, 'precio_unitario': l.precio_unitario,
                   'porcentaje_descuento': l.porcentaje_descuento, 'porcentaje_impuesto': l.porcentaje_impuesto}
                  for l in original.lineas_ordenadas()]
        return _guardar(factura, lineas)
