"""
Patrón Command (Bloque 6, IComandoMasivo): cada acción en bloque de CU-33 es un objeto que guarda
sus elementos y parámetros y ofrece `contar_afectados()`, `es_sensible()`, `ejecutar()` y
`obtener_resultado()`. AccionMasiva es el invocador: muestra cuántos elementos afecta, exige la
confirmación y solo entonces ejecuta el comando y devuelve éxitos y errores (FR51).

No hay `deshacer()`: algunas acciones (envíos al cliente) son irreversibles. Tampoco existe un
«marcar como pagadas» masivo: los cobros siempre se validan uno a uno con su justificante.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from django.utils import timezone

from configuracion.servicios import auditar


@dataclass
class ResultadoMasivo:
    total: int = 0
    exitos: int = 0
    errores: list = field(default_factory=list)
    archivo: bytes = b''
    nombre_archivo: str = ''


class IComandoMasivo(ABC):
    descripcion = ''
    sensible = False        # las acciones sensibles piden una confirmación adicional (CU-33 4a)

    def __init__(self, elementos, usuario):
        self.elementos = list(elementos)
        self.usuario = usuario
        self.resultado = ResultadoMasivo(total=len(self.elementos))

    def contar_afectados(self):
        return len(self.elementos)

    def es_sensible(self):
        return self.sensible

    @abstractmethod
    def ejecutar(self):
        """Aplica la acción a todos los elementos; un fallo aislado no detiene el resto."""

    def obtener_resultado(self):
        return self.resultado


class ReasignarClientesCommand(IComandoMasivo):
    descripcion = 'Reasignar clientes'
    sensible = True

    def __init__(self, elementos, usuario, nuevo):
        super().__init__(elementos, usuario)
        self.nuevo = nuevo

    def ejecutar(self):
        from clientes.servicios import asignar_responsable
        r = asignar_responsable(self.elementos, self.nuevo, self.usuario)
        self.resultado.exitos = r['ok']
        self.resultado.errores = r['errores']


class CambiarSectorCommand(IComandoMasivo):
    descripcion = 'Cambiar el sector'
    sensible = True

    def __init__(self, elementos, usuario, sector):
        super().__init__(elementos, usuario)
        self.sector = sector.strip()

    def ejecutar(self):
        if not self.sector:
            self.resultado.errores.append('Indica el nuevo sector.')
            return
        for c in self.elementos:
            try:
                anterior = c.sector
                c.sector = self.sector[:60]
                c.save(update_fields=['sector'])
                auditar(self.usuario, 'Cambiar sector', c.nombre, anterior, c.sector)
                self.resultado.exitos += 1
            except Exception as e:  # noqa: BLE001
                self.resultado.errores.append(f'{c.nombre}: {e}')


class ExportarSeleccionCommand(IComandoMasivo):
    descripcion = 'Exportar la selección'

    def ejecutar(self):
        from informes.servicios import _csv, datos_informe
        cab, filas = datos_informe('clientes', self.usuario, {'ids': [c.pk for c in self.elementos]})
        self.resultado.archivo = _csv(cab, filas)
        self.resultado.nombre_archivo = 'clientes_seleccion.csv'
        self.resultado.exitos = len(filas)


class InformeSeleccionCommand(IComandoMasivo):
    descripcion = 'Informe de facturas de la selección'

    def ejecutar(self):
        from facturacion.models import Factura
        from informes.servicios import _csv, _f
        from nucleo.dinero import formato_numero
        facturas = Factura.objects.filter(cliente__in=self.elementos, numero__isnull=False).select_related('cliente').order_by('cliente', 'fecha')
        filas = [[f.cliente.razon_social, f.numero_completo, _f(f.fecha_emision), f.get_tipo_display(), f.estado_visible,
                  formato_numero(f.importe_total), formato_numero(f.pendiente), f.moneda] for f in facturas]
        self.resultado.archivo = _csv(['Cliente', 'Factura', 'Emisión', 'Tipo', 'Estado', 'Total', 'Pendiente', 'Moneda'], filas)
        self.resultado.nombre_archivo = 'facturas_seleccion.csv'
        self.resultado.exitos = len(self.elementos)


class EnvioMasivoFacturasCommand(IComandoMasivo):
    descripcion = 'Reenviar facturas'
    sensible = True

    def ejecutar(self):
        from facturacion.servicios import enviar_factura
        for f in self.elementos:
            try:
                envios = enviar_factura(f, self.usuario, reintento=True)
                if any(e.exitoso for e in envios):
                    self.resultado.exitos += 1
                else:
                    self.resultado.errores.append(f'{f.numero_completo}: no se pudo enviar')
            except Exception as e:  # noqa: BLE001
                self.resultado.errores.append(f'{f.numero_completo}: {e}')


class AccionNoConfirmada(Exception):
    pass


class AccionMasiva:
    """Invocador de los comandos masivos: nada se ejecuta sin confirmación (CU-33)."""

    def __init__(self, comando: IComandoMasivo):
        self.comando = comando
        self.confirmada = False
        self.fecha_ejecucion = None

    def previsualizar_afectados(self):
        return self.comando.contar_afectados()

    def es_sensible(self):
        return self.comando.es_sensible()

    def confirmar(self):
        self.confirmada = True

    def ejecutar_comando(self) -> ResultadoMasivo:
        if not self.confirmada:
            raise AccionNoConfirmada('Confirma la acción antes de ejecutarla.')
        self.comando.ejecutar()
        self.fecha_ejecucion = timezone.now()
        r = self.comando.obtener_resultado()
        auditar(self.comando.usuario, 'Acción masiva', self.comando.descripcion, f'{r.total} elementos',
                f'{r.exitos} correctos · {len(r.errores)} errores')
        return r

    def obtener_informe_resultados(self):
        r = self.comando.obtener_resultado()
        texto = f'{self.comando.descripcion}: {r.exitos} de {r.total} correctos'
        return texto + (f'. Errores: {"; ".join(r.errores)}' if r.errores else '')
