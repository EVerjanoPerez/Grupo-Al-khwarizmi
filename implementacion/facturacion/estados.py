"""
Patrón State (Bloque 4, IEstadoFactura): el comportamiento de una factura depende de su estado.

Cada estado decide qué se puede hacer con la factura (editarla, borrarla, emitirla, cobrarla,
rectificarla, anularla) y a qué estados puede pasar. La clase Factura delega en su estado
actual en lugar de llenar el código de condicionales.
"""


class TransicionNoPermitida(Exception):
    pass


class IEstadoFactura:
    codigo = ''
    editable = False        # se puede corregir libremente (FR28)
    borrable = False        # solo los borradores que nunca se emitieron (FR30)
    emitible = False
    cobrable = False        # admite cobros y recordatorios
    rectificable = False
    anulable = False
    siguientes = frozenset()

    def comprobar(self, accion):
        if not getattr(self, accion):
            raise TransicionNoPermitida(f'No se puede {ACCIONES[accion]} una factura en estado {self.codigo.lower()}.')

    def puede_pasar_a(self, nuevo):
        return nuevo in self.siguientes


ACCIONES = {'editable': 'editar', 'borrable': 'borrar', 'emitible': 'emitir', 'cobrable': 'cobrar',
            'rectificable': 'rectificar', 'anulable': 'anular'}


class EstadoBorrador(IEstadoFactura):
    codigo = 'BORRADOR'
    editable = borrable = emitible = True
    siguientes = frozenset({'PENDIENTE_APROBACION', 'EMITIDA'})


class EstadoPendienteAprobacion(IEstadoFactura):
    codigo = 'PENDIENTE_APROBACION'
    emitible = True
    siguientes = frozenset({'BORRADOR', 'EMITIDA'})


class EstadoEmitida(IEstadoFactura):
    codigo = 'EMITIDA'
    cobrable = rectificable = anulable = True
    siguientes = frozenset({'PAGADA', 'VENCIDA', 'RECTIFICADA', 'ANULADA', 'INCOBRABLE'})


class EstadoVencida(EstadoEmitida):
    codigo = 'VENCIDA'
    siguientes = frozenset({'PAGADA', 'EMITIDA', 'RECTIFICADA', 'ANULADA', 'INCOBRABLE'})


class EstadoPagada(IEstadoFactura):
    codigo = 'PAGADA'
    rectificable = True
    siguientes = frozenset({'EMITIDA', 'VENCIDA', 'RECTIFICADA'})   # al deshacer una conciliación (FR43.3)


class EstadoIncobrable(IEstadoFactura):
    codigo = 'INCOBRABLE'
    siguientes = frozenset({'PAGADA'})


class EstadoFinal(IEstadoFactura):
    """Rectificada o anulada: la factura conserva su número y ya no cambia."""


class EstadoRectificada(EstadoFinal):
    codigo = 'RECTIFICADA'


class EstadoAnulada(EstadoFinal):
    codigo = 'ANULADA'


ESTADOS = {e.codigo: e() for e in (EstadoBorrador, EstadoPendienteAprobacion, EstadoEmitida, EstadoVencida,
                                    EstadoPagada, EstadoIncobrable, EstadoRectificada, EstadoAnulada)}
