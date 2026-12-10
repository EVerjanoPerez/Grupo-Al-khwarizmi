from django.apps import AppConfig


class FacturacionConfig(AppConfig):
    name = 'facturacion'

    def ready(self):
        # Patrón Observer: la auditoría (CU-20) y las notificaciones al responsable (CU-32)
        # se enteran de cada cambio de estado de una factura sin que Factura las conozca.
        from configuracion.models import RegistroAuditoria
        from .models import Factura
        from .observadores import ObservadorNotificaciones
        Factura.suscribir_observador(RegistroAuditoria)
        Factura.suscribir_observador(ObservadorNotificaciones)
