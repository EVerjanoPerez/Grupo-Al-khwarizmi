from django.apps import AppConfig


class FacturacionConfig(AppConfig):
    name = 'facturacion'

    def ready(self):
        # Patrón Observer: la auditoría (CU-20) se entera de cada cambio de estado de una factura
        # sin que Factura la conozca.
        from configuracion.models import RegistroAuditoria
        from .models import Factura
        Factura.suscribir_observador(RegistroAuditoria)
