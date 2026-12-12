from django.test import TestCase

from informes.comandos import (AccionMasiva, AccionNoConfirmada, ExportarSeleccionCommand, ReasignarClientesCommand,
                               TipoAccionMasiva)
from nucleo import pruebas


class AccionMasivaTests(TestCase):
    """Patrón Command: el invocador muestra los afectados y no ejecuta nada sin confirmación (CU-33)."""

    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.clientes = [pruebas.cliente(self.tarifas['A'], self.u['usuario'], nombre=f'Cliente {i}', nif=f'B0000000{i}')
                         for i in range(3)]

    def test_no_se_ejecuta_sin_confirmar(self):
        accion = AccionMasiva(TipoAccionMasiva.REASIGNAR_CLIENTES, self.u['admin'])
        comando = ReasignarClientesCommand(self.clientes, self.u['admin'], self.u['admin'])
        self.assertEqual(accion.previsualizar_afectados(self.clientes), 3)
        self.assertTrue(accion.es_sensible())
        with self.assertRaises(AccionNoConfirmada):
            accion.ejecutar_comando(comando)
        self.clientes[0].refresh_from_db()
        self.assertEqual(self.clientes[0].responsable, self.u['usuario'])

    def test_confirmada_se_ejecuta_y_resume(self):
        accion = AccionMasiva(TipoAccionMasiva.REASIGNAR_CLIENTES, self.u['admin'])
        comando = ReasignarClientesCommand(self.clientes, self.u['admin'], self.u['admin'])
        accion.confirmar()
        accion.ejecutar_comando(comando)
        self.assertEqual((accion.total_procesados, accion.total_exitosos, accion.total_fallidos), (3, 3, 0))
        self.assertIsNotNone(accion.fecha_ejecucion)
        self.assertIn('3 de 3 correctos', accion.obtener_informe_resultados())
        self.assertEqual(comando.obtener_resultado(), 'Reasignar clientes: 3 de 3 correctos')
        self.clientes[0].refresh_from_db()
        self.assertEqual(self.clientes[0].responsable, self.u['admin'])

    def test_exportar_e_informe_de_la_seleccion(self):
        for tipo, contenido, nombre in [(TipoAccionMasiva.EXPORTAR_SELECCION, 'clientes', 'clientes_seleccion.csv'),
                                        (TipoAccionMasiva.GENERAR_INFORMES, 'facturas', 'facturas_seleccion.csv')]:
            accion = AccionMasiva(tipo, self.u['admin'])
            comando = ExportarSeleccionCommand(self.clientes, self.u['admin'], contenido)
            self.assertFalse(accion.es_sensible())
            accion.confirmar()
            accion.ejecutar_comando(comando)
            self.assertEqual(comando.nombre_archivo, nombre)
            self.assertTrue(comando.archivo)
            self.assertEqual(accion.total_exitosos, 3)
