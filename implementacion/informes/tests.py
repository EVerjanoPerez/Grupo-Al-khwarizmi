from django.test import TestCase

from informes.comandos import AccionMasiva, AccionNoConfirmada, CambiarSectorCommand
from nucleo import pruebas


class AccionMasivaTests(TestCase):
    """Patrón Command: el invocador muestra los afectados y no ejecuta nada sin confirmación (CU-33)."""

    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.clientes = [pruebas.cliente(self.tarifas['A'], self.u['usuario'], nombre=f'Cliente {i}', nif=f'B0000000{i}')
                         for i in range(3)]

    def test_no_se_ejecuta_sin_confirmar(self):
        accion = AccionMasiva(CambiarSectorCommand(self.clientes, self.u['admin'], 'Hostelería'))
        self.assertEqual(accion.previsualizar_afectados(), 3)
        self.assertTrue(accion.es_sensible())
        with self.assertRaises(AccionNoConfirmada):
            accion.ejecutar_comando()
        self.clientes[0].refresh_from_db()
        self.assertEqual(self.clientes[0].sector, 'Alimentación')

    def test_confirmada_se_ejecuta_y_resume(self):
        accion = AccionMasiva(CambiarSectorCommand(self.clientes, self.u['admin'], 'Hostelería'))
        accion.confirmar()
        r = accion.ejecutar_comando()
        self.assertEqual((r.total, r.exitos, r.errores), (3, 3, []))
        self.assertIsNotNone(accion.fecha_ejecucion)
        self.assertIn('3 de 3 correctos', accion.obtener_informe_resultados())
