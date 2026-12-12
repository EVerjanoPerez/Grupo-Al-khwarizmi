"""Patrón Observer (Bloque 4, IObservadorFactura): la factura avisa de sus cambios de estado y los
observadores reaccionan sin que la factura los conozca. El observador es RegistroAuditoria
(configuracion.models), que deja la traza inmutable de cada cambio (CU-20). Se suscribe con
Factura.suscribir_observador() al arrancar la aplicación (facturacion/apps.py).

El observador recibe solo la factura. Lo que necesita saber del cambio lo lee de ella: el estado
actual, `estado_anterior`, `causa_cambio` (FR21: cada cambio de estado tiene una causa registrada) y
`usuario_cambio`, que Factura deja preparados antes de llamar a notificar_observadores()."""


class IObservadorFactura:
    """Contrato de los observadores de la factura."""

    @staticmethod
    def al_cambiar_estado(factura):
        raise NotImplementedError
