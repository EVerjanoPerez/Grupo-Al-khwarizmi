"""Patrón Observer (Bloque 4, IObservadorFactura): la factura avisa de sus cambios de estado y los
observadores reaccionan sin que la factura los conozca. RegistroAuditoria (configuracion.models)
deja la traza y ObservadorNotificaciones avisa al responsable del cliente (FR44, FR46).
Se suscriben con Factura.suscribir_observador() al arrancar la aplicación (facturacion/apps.py).

`anterior` y `nuevo` son códigos de EstadoFactura (por ejemplo 'EMITIDA'); `causa` explica el
cambio (FR21)."""
from nucleo.dinero import formato_importe


class IObservadorFactura:
    """Cada observador recibe la factura, el estado anterior, el nuevo, quién lo cambió y por qué."""

    @staticmethod
    def al_cambiar_estado(factura, anterior, nuevo, usuario=None, causa=''):
        raise NotImplementedError


class ObservadorNotificaciones(IObservadorFactura):
    MENSAJES = {
        'PAGADA': ('PAGO', 'MEDIA', '{cliente} ha pagado {numero}'),
        'VENCIDA': ('VENCIMIENTO', 'ALTA', 'Ha vencido la factura {numero}'),
        'INCOBRABLE': ('SISTEMA', 'MEDIA', 'Declarada incobrable la factura {numero}'),
        'ANULADA': ('SISTEMA', 'MEDIA', 'Anulada la factura {numero}'),
    }

    @staticmethod
    def al_cambiar_estado(factura, anterior, nuevo, usuario=None, causa=''):
        from usuarios.servicios import notificar
        if nuevo not in ObservadorNotificaciones.MENSAJES or not factura.cliente.responsable:
            return
        categoria, prioridad, texto = ObservadorNotificaciones.MENSAJES[nuevo]
        responsable = factura.cliente.responsable
        if usuario and usuario == responsable and nuevo != 'VENCIDA':
            return
        notificar(responsable, texto.format(cliente=factura.cliente.nombre, numero=factura.numero_completo),
                  categoria=categoria, prioridad=prioridad,
                  detalle=f'{factura.cliente.nombre} · {formato_importe(factura.importe_total, factura.moneda)}',
                  elemento=('FACTURA', factura.pk))
