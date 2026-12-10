"""
Patrón State (Bloque 4, IEstadoFactura): el comportamiento de una factura depende de su estado.

Cada estado decide si admite una operación (editar, borrar, emitir, cobrar, rectificar, anular o
declarar incobrable) y, si la admite y supone un cambio de estado, llama a factura.cambiar_estado().
Las operaciones que un estado no admite devuelven False. La clase Factura delega en su estado
actual en lugar de llenar el código de condicionales.

Hay una única instancia de cada estado (ESTADOS), compartida por todas las facturas.
"""


class TransicionNoPermitida(Exception):
    pass


class IEstadoFactura:
    codigo = ''
    siguientes = frozenset()

    def obtener_estado(self):
        return self.codigo

    def puede_pasar_a(self, nuevo):
        return nuevo in self.siguientes

    # Por defecto ningún estado admite nada: cada estado concreto redefine lo que sí admite.
    def editar(self, factura):
        return False

    def eliminar(self, factura):
        return False

    def emitir(self, factura, usuario=None):
        return False

    def registrar_cobro(self, factura, cobro=None, usuario=None):
        return False

    def rectificar(self, factura, motivo='', usuario=None):
        return False

    def anular(self, factura, motivo='', usuario=None):
        return False

    def declarar_incobrable(self, factura, motivo='', usuario=None):
        return False


def exigir(admitida, accion, factura):
    """Convierte la respuesta de un estado en un error legible si la operación no se admite."""
    if not admitida:
        raise TransicionNoPermitida(f'No se puede {accion} una factura en estado {factura.get_estado_display().lower()}.')


class EstadoBorrador(IEstadoFactura):
    codigo = 'BORRADOR'
    siguientes = frozenset({'PENDIENTE_APROBACION', 'EMITIDA'})

    def editar(self, factura):
        return True       # se corrige libremente (FR28)

    def eliminar(self, factura):
        return True       # solo los borradores que nunca se emitieron (FR30)

    def emitir(self, factura, usuario=None):
        factura.cambiar_estado('EMITIDA', usuario, 'Emitida')
        return True


class EstadoPendienteAprobacion(IEstadoFactura):
    codigo = 'PENDIENTE_APROBACION'
    siguientes = frozenset({'BORRADOR', 'EMITIDA'})

    def emitir(self, factura, usuario=None):
        factura.cambiar_estado('EMITIDA', usuario, 'Emitida')
        return True


class EstadoEmitida(IEstadoFactura):
    codigo = 'EMITIDA'
    siguientes = frozenset({'PAGADA', 'VENCIDA', 'RECTIFICADA', 'ANULADA', 'INCOBRABLE'})

    def registrar_cobro(self, factura, cobro=None, usuario=None):
        """Admite cobros; solo pasa a pagada cuando lo cobrado coincide con el total (FR43.2, FR44)."""
        if factura.cobrado == factura.importe_total:
            factura.cambiar_estado('PAGADA', usuario, 'Cobro detectado o validado')
        return True

    def rectificar(self, factura, motivo='', usuario=None):
        factura.cambiar_estado('RECTIFICADA', usuario, motivo or 'Rectificada')
        return True

    def anular(self, factura, motivo='', usuario=None):
        factura.cambiar_estado('ANULADA', usuario, f'Anulada · {motivo}' if motivo else 'Anulada')
        return True

    def declarar_incobrable(self, factura, motivo='', usuario=None):
        factura.cambiar_estado('INCOBRABLE', usuario, f'Incobrable · {motivo}' if motivo else 'Incobrable')
        return True


class EstadoVencida(EstadoEmitida):
    """Se comporta como una emitida; además puede volver a emitida si cambia el vencimiento."""
    codigo = 'VENCIDA'
    siguientes = frozenset({'PAGADA', 'EMITIDA', 'RECTIFICADA', 'ANULADA', 'INCOBRABLE'})


class EstadoPagada(IEstadoFactura):
    codigo = 'PAGADA'
    siguientes = frozenset({'EMITIDA', 'VENCIDA', 'RECTIFICADA'})   # al deshacer una conciliación (FR43.3)

    def rectificar(self, factura, motivo='', usuario=None):
        factura.cambiar_estado('RECTIFICADA', usuario, motivo or 'Rectificada')
        return True


class EstadoIncobrable(IEstadoFactura):
    """Deuda dada por perdida: ya no admite cobros, rectificaciones ni anulaciones."""
    codigo = 'INCOBRABLE'


class EstadoFinal(IEstadoFactura):
    """Rectificada o anulada: la factura conserva su número y ya no cambia."""

    def puede_pasar_a(self, nuevo):
        return False


class EstadoRectificada(EstadoFinal):
    codigo = 'RECTIFICADA'


class EstadoAnulada(EstadoFinal):
    codigo = 'ANULADA'


ESTADOS = {e.codigo: e() for e in (EstadoBorrador, EstadoPendienteAprobacion, EstadoEmitida, EstadoVencida,
                                    EstadoPagada, EstadoIncobrable, EstadoRectificada, EstadoAnulada)}
