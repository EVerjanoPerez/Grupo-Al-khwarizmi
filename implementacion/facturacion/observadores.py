"""Patrón Observer (Bloque 4, IObservadorFactura): la factura avisa de sus cambios de estado y los
observadores reaccionan sin que la factura los conozca. RegistroAuditoria (configuracion.models)
deja la traza y ObservadorNotificaciones avisa al responsable del cliente (FR44, FR46)."""
from nucleo.dinero import formato_importe


class IObservadorFactura:
    @staticmethod
    def al_cambiar_estado(factura, anterior, nuevo, usuario=None, causa=''):
        raise NotImplementedError


class ObservadorNotificaciones(IObservadorFactura):
    MENSAJES = {
        'Pagada': ('PAGO', 'MEDIA', '{cliente} ha pagado {numero}'),
        'Vencida': ('VENCIMIENTO', 'ALTA', 'Ha vencido la factura {numero}'),
        'Incobrable': ('SISTEMA', 'MEDIA', 'Declarada incobrable la factura {numero}'),
        'Anulada': ('SISTEMA', 'MEDIA', 'Anulada la factura {numero}'),
    }

    @staticmethod
    def al_cambiar_estado(factura, anterior, nuevo, usuario=None, causa=''):
        from usuarios.servicios import notificar
        if nuevo not in ObservadorNotificaciones.MENSAJES or not factura.cliente.responsable:
            return
        categoria, prioridad, texto = ObservadorNotificaciones.MENSAJES[nuevo]
        responsable = factura.cliente.responsable
        if usuario and usuario == responsable and nuevo != 'Vencida':
            return
        notificar(responsable, texto.format(cliente=factura.cliente.nombre, numero=factura.numero_completo),
                  categoria=categoria, prioridad=prioridad,
                  detalle=f'{factura.cliente.nombre} · {formato_importe(factura.importe_total, factura.moneda)}',
                  elemento=('FACTURA', factura.pk))
