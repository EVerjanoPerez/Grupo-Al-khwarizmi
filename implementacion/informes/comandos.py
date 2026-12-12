"""
Patrón Command (Bloque 6, IComandoMasivo): cada acción en bloque de CU-33 es un objeto que guarda
sus elementos y parámetros y ofrece `ejecutar()` y `obtener_resultado()`. Los comandos son
ReasignarClientesCommand, EnvioMasivoFacturasCommand y ExportarSeleccionCommand (este último
también genera el informe de facturas de la selección).

AccionMasiva es el invocador: muestra cuántos elementos afecta, exige la confirmación (doble si la
acción es sensible) y solo entonces ejecuta el comando y registra el resultado de cada elemento,
con sus éxitos y errores (FR51).

No hay `deshacer()`: algunas acciones (envíos al cliente) son irreversibles. Tampoco existe un
«marcar como pagadas» masivo: los cobros siempre se validan uno a uno con su justificante.
"""
from abc import ABC, abstractmethod

from django.db import models
from django.utils import timezone

from configuracion.servicios import auditar


class TipoAccionMasiva(models.TextChoices):
    REASIGNAR_CLIENTES = 'REASIGNAR_CLIENTES', 'Reasignar clientes'
    EXPORTAR_SELECCION = 'EXPORTAR_SELECCION', 'Exportar la selección'
    CAMBIAR_SECTOR = 'CAMBIAR_SECTOR', 'Cambiar el sector'
    GENERAR_INFORMES = 'GENERAR_INFORMES', 'Generar informes'
    ENVIO_MASIVO_FACTURAS = 'ENVIO_MASIVO_FACTURAS', 'Reenviar facturas'


# Acciones que piden una confirmación explícita adicional (CU-33 4a)
ACCIONES_SENSIBLES = {TipoAccionMasiva.REASIGNAR_CLIENTES, TipoAccionMasiva.CAMBIAR_SECTOR,
                      TipoAccionMasiva.ENVIO_MASIVO_FACTURAS}


class IComandoMasivo(ABC):
    """Interfaz del Command. Cada comando deja el resultado de cada elemento en
    `resultados_por_elemento` (éxito o no) y `errores_detalle` (motivo de cada fallo)."""

    @abstractmethod
    def ejecutar(self):
        """Aplica la acción a todos los elementos; un fallo aislado no detiene el resto."""

    @abstractmethod
    def obtener_resultado(self) -> str:
        """Resumen en texto del resultado."""


def _resumen(descripcion, resultados):
    correctos = sum(1 for ok in resultados.values() if ok)
    return f'{descripcion}: {correctos} de {len(resultados)} correctos'


class ReasignarClientesCommand(IComandoMasivo):
    descripcion = 'Reasignar clientes'

    def __init__(self, clientes, usuario, nuevo):
        self.clientes, self.usuario, self.nuevo = list(clientes), usuario, nuevo
        self.resultados_por_elemento, self.errores_detalle = {}, {}

    def ejecutar(self):
        from clientes.servicios import asignar_responsable
        try:
            asignar_responsable(self.clientes, self.nuevo, self.usuario)   # un solo aviso al nuevo responsable
        except Exception as e:  # noqa: BLE001
            for c in self.clientes:
                self.resultados_por_elemento[c.nombre] = False
                self.errores_detalle[c.nombre] = str(e)
            return
        for c in self.clientes:
            self.resultados_por_elemento[c.nombre] = True

    def obtener_resultado(self):
        return _resumen(self.descripcion, self.resultados_por_elemento)


class ExportarSeleccionCommand(IComandoMasivo):
    """Exporta los clientes seleccionados o, con `contenido='facturas'`, el informe de sus facturas,
    en CSV. El fichero queda en `archivo` y `nombre_archivo`."""

    def __init__(self, clientes, usuario, contenido='clientes'):
        self.clientes, self.usuario, self.contenido = list(clientes), usuario, contenido
        self.descripcion = 'Informe de facturas de la selección' if contenido == 'facturas' else 'Exportar la selección'
        self.resultados_por_elemento, self.errores_detalle = {}, {}
        self.archivo, self.nombre_archivo = b'', ''

    def ejecutar(self):
        from informes.servicios import _csv, _f, datos_informe
        if self.contenido == 'facturas':
            from facturacion.models import Factura
            from nucleo.dinero import formato_numero
            facturas = (Factura.objects.filter(cliente__in=self.clientes, numero__isnull=False)
                        .select_related('cliente').order_by('cliente', 'fecha'))
            filas = [[f.cliente.razon_social, f.numero_completo, _f(f.fecha_emision), f.get_tipo_display(), f.estado_visible,
                      formato_numero(f.importe_total), formato_numero(f.pendiente), f.moneda] for f in facturas]
            self.archivo = _csv(['Cliente', 'Factura', 'Emisión', 'Tipo', 'Estado', 'Total', 'Pendiente', 'Moneda'], filas)
            self.nombre_archivo = 'facturas_seleccion.csv'
        else:
            cab, filas = datos_informe('clientes', self.usuario, {'ids': [c.pk for c in self.clientes]})
            self.archivo = _csv(cab, filas)
            self.nombre_archivo = 'clientes_seleccion.csv'
        for c in self.clientes:
            self.resultados_por_elemento[c.nombre] = True

    def obtener_resultado(self):
        return _resumen(self.descripcion, self.resultados_por_elemento)


class EnvioMasivoFacturasCommand(IComandoMasivo):
    descripcion = 'Reenviar facturas'

    def __init__(self, facturas, usuario):
        self.facturas, self.usuario = list(facturas), usuario
        self.resultados_por_elemento, self.errores_detalle = {}, {}

    def ejecutar(self):
        from facturacion.servicios import enviar_factura
        for f in self.facturas:
            try:
                envios = enviar_factura(f, self.usuario, reintento=True)
                ok = any(e.exitoso for e in envios)
                self.resultados_por_elemento[f.numero_completo] = ok
                if not ok:
                    self.errores_detalle[f.numero_completo] = 'no se pudo enviar'
            except Exception as e:  # noqa: BLE001
                self.resultados_por_elemento[f.numero_completo] = False
                self.errores_detalle[f.numero_completo] = str(e)

    def obtener_resultado(self):
        return _resumen(self.descripcion, self.resultados_por_elemento)


class AccionNoConfirmada(Exception):
    pass


class AccionMasiva:
    """Invocador de los comandos masivos: nada se ejecuta sin confirmación (CU-33)."""

    def __init__(self, tipo_accion, ejecutado_por=None):
        self.tipo_accion = TipoAccionMasiva(tipo_accion)
        self.ejecutado_por = ejecutado_por
        self.confirmada = False
        self.fecha_ejecucion = None
        self.total_procesados = self.total_exitosos = self.total_fallidos = 0
        self.resultados_por_elemento = {}
        self.errores_detalle = {}

    def previsualizar_afectados(self, elementos):
        """Cuántos elementos se verán afectados (CU-33, paso 3)."""
        return len(elementos)

    def es_sensible(self):
        return self.tipo_accion in ACCIONES_SENSIBLES

    def confirmar(self):
        self.confirmada = True

    def ejecutar_comando(self, comando: IComandoMasivo):
        if not self.confirmada:
            raise AccionNoConfirmada('Confirma la acción antes de ejecutarla.')
        comando.ejecutar()
        self.fecha_ejecucion = timezone.now()
        self.resultados_por_elemento = dict(comando.resultados_por_elemento)
        self.errores_detalle = dict(comando.errores_detalle)
        self.total_procesados = len(self.resultados_por_elemento)
        self.total_exitosos = sum(1 for ok in self.resultados_por_elemento.values() if ok)
        self.total_fallidos = self.total_procesados - self.total_exitosos
        auditar(self.ejecutado_por, 'Acción masiva', self.tipo_accion.label, f'{self.total_procesados} elementos',
                f'{self.total_exitosos} correctos · {self.total_fallidos} errores')

    def obtener_informe_resultados(self):
        texto = f'{self.tipo_accion.label}: {self.total_exitosos} de {self.total_procesados} correctos'
        if self.errores_detalle:
            texto += '. Errores: ' + '; '.join(f'{k}: {v}' for k, v in self.errores_detalle.items())
        return texto
