"""
Patrón Factory Method (Bloque 4, IFabricaFactura): cada fábrica sabe crear e inicializar un tipo
de factura con sus reglas (puntual en CU-28, recurrente mensual en CU-06/CU-29, rectificativa
vinculada en CU-21). Quien genera facturas recibe la fábrica y no conoce la clase concreta.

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
    """Creador abstracto. crear_factura() es común a todas las fábricas: crea la factura y llama a
    los dos pasos que cada fábrica redefine, inicializar() y crear_lineas() (los métodos fábrica).

    `datos` según la fábrica:
    - Puntual: lineas, fecha_vencimiento, centro_coste, notas (CU-28).
    - Recurrente: suscripcion, mes y, si hay prorrateo, desde (CU-06, CU-29).
    - Rectificativa: original, motivo, importe_correcto, concepto (CU-21).
    """
    tipo = ''

    def crear_factura(self, cliente, usuario=None, **datos):
        from configuracion.servicios import config
        factura = Factura(cliente=cliente, tipo=self.tipo, moneda=cliente.moneda, creada_por=usuario,
                          idioma=(cliente.contacto_principal.idioma if cliente.contacto_principal else cliente.idioma))
        self.inicializar(factura, config(), **datos)
        factura.save()
        for orden, linea in enumerate(self.crear_lineas(factura, config(), **datos)):
            LineaFactura.objects.create(factura=factura, orden=orden, **linea)
        factura.recalcular_totales()
        factura.save()
        return factura

    @abstractmethod
    def inicializar(self, factura, cfg, **datos):
        """Fechas, serie y datos propios del tipo de factura."""

    @abstractmethod
    def crear_lineas(self, factura, cfg, **datos):
        """Devuelve las líneas (dicts con concepto, cantidad, precio_unitario…)."""


class FabricaFacturaPuntual(IFabricaFactura):
    tipo = Factura.Tipo.PUNTUAL

    def inicializar(self, factura, cfg, fecha=None, fecha_vencimiento=None, centro_coste='', notas='', **_):
        factura.fecha = fecha or factura.fecha
        factura.fecha_vencimiento = fecha_vencimiento or (factura.fecha + timedelta(days=cfg.plazo_pago_defecto))
        factura.centro_coste = centro_coste
        factura.notas = notas

    def crear_lineas(self, factura, cfg, lineas=(), **_):
        return list(lineas)


class FabricaFacturaRecurrente(IFabricaFactura):
    """Factura mensual de una suscripción. Si se indica `desde`, es la factura proporcional del
    primer mes (FR14.2): del día de alta a fin de mes."""
    tipo = Factura.Tipo.RECURRENTE

    def inicializar(self, factura, cfg, suscripcion=None, mes=None, desde=None, **_):
        emision = desde or primer_dia(mes)
        factura.suscripcion = suscripcion
        factura.fecha = emision
        factura.mes_facturado = mes_clave(mes)
        dia = min(suscripcion.dia_vencimiento, ultimo_dia(mes).day)
        vence = date(mes.year, mes.month, dia)
        if desde and vence < desde + timedelta(days=cfg.plazo_pago_defecto - 1):
            vence = desde + timedelta(days=cfg.plazo_pago_defecto)
        factura.fecha_vencimiento = siguiente_laborable(vence, festivos_set())

    def crear_lineas(self, factura, cfg, suscripcion=None, mes=None, desde=None, cuota=None, **_):
        idioma = factura.idioma
        cuota = suscripcion.cuota_para(mes) if cuota is None else cuota
        concepto = f'Cuota {suscripcion.plan} · {nombre_mes(mes, idioma)}'
        if desde:
            dias, cuota = suscripcion.prorrateo(desde)
            concepto = f'Cuota {suscripcion.plan} · del {desde.day} al {ultimo_dia(desde).day} de {nombre_mes(desde, idioma)} ({dias} días)'
        notas = []
        for exc in suscripcion.excepciones_vigentes(mes):
            if exc.tipo in ('DESCUENTO', 'PRECIO_PACTADO', 'MES_GRATIS'):
                cuota = exc.aplicar(cuota)
                notas.append(exc.descripcion)
        if notas:
            concepto += ' · ' + ', '.join(notas)
        tasa = cfg.impuesto_defecto
        return [{'concepto': concepto, 'cantidad': Decimal(1), 'precio_unitario': base_desde_total(cuota, tasa),
                 'porcentaje_descuento': CERO, 'porcentaje_impuesto': tasa}]


class FabricaFacturaRectificativa(IFabricaFactura):
    """Rectificativa por diferencias vinculada a la original (FR29). El importe de la línea es la
    diferencia entre el importe correcto y el original (negativa si es a favor del cliente)."""
    tipo = Factura.Tipo.RECTIFICATIVA

    def inicializar(self, factura, cfg, original=None, motivo='', **_):
        factura.factura_original = original
        factura.suscripcion = original.suscripcion
        factura.moneda = original.moneda
        factura.idioma = original.idioma
        factura.centro_coste = original.centro_coste
        factura.motivo = motivo
        factura.fecha_vencimiento = factura.fecha + timedelta(days=cfg.plazo_pago_defecto)

    def crear_lineas(self, factura, cfg, original=None, importe_correcto=None, concepto='', **_):
        diferencia = redondear(a_decimal(importe_correcto) - original.importe_total)
        lineas_orig = original.lineas_ordenadas()
        tasa = lineas_orig[0].porcentaje_impuesto if lineas_orig else cfg.impuesto_defecto
        texto = f'Rectificación de {original.numero_completo}' + (f' · {concepto}' if concepto else '')
        return [{'concepto': texto, 'cantidad': Decimal(1), 'precio_unitario': base_desde_total(diferencia, tasa),
                 'porcentaje_descuento': CERO, 'porcentaje_impuesto': tasa}]
