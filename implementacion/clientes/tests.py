from datetime import timedelta
from decimal import Decimal

from django.test import TestCase

from clientes import servicios as srv
from clientes.models import clientes_visibles
from facturacion import servicios as fsrv
from nucleo import pruebas
from nucleo.fechas import hoy


class PermisosTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.mio = pruebas.cliente(self.tarifas['A'], self.u['usuario'], 'Mío', 'B11111111')
        self.ajeno = pruebas.cliente(self.tarifas['A'], self.u['otro'], 'Ajeno', 'B22222222')

    def test_usuario_solo_ve_sus_clientes_tambien_por_url(self):
        self.assertEqual(list(clientes_visibles(self.u['usuario'])), [self.mio])
        self.client.force_login(self.u['usuario'])
        self.assertEqual(self.client.get(f'/clientes/{self.mio.pk}/').status_code, 200)
        self.assertEqual(self.client.get(f'/clientes/{self.ajeno.pk}/').status_code, 404)
        self.assertEqual(self.client.get('/configuracion/').status_code, 403)
        self.assertEqual(self.client.get('/informes/').status_code, 403)

    def test_delegacion_temporal_da_acceso_y_caduca(self):
        d = srv.crear_delegacion(self.u['otro'], self.u['usuario'], hoy(), hoy() + timedelta(days=3), [self.ajeno], self.u['admin'])
        self.assertIn(self.ajeno, clientes_visibles(self.u['usuario']))
        srv.cancelar_delegacion(d, self.u['admin'])
        self.assertNotIn(self.ajeno, clientes_visibles(self.u['usuario']))

    def test_sin_sesion_redirige_al_login(self):
        self.assertEqual(self.client.get('/clientes/')['Location'], '/acceso/?next=/clientes/')


class ClientesTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.c = pruebas.cliente(self.tarifas['B'], self.u['usuario'])

    def test_duplicados_por_nif(self):
        self.assertTrue(srv.posibles_duplicados('b-12345674').exists())

    def test_activar_recurrente_a_mitad_de_mes_emite_prorrateo(self):
        inicio = hoy() if hoy().day != 1 else hoy() + timedelta(days=1)
        if inicio > hoy():
            return
        s = srv.activar_recurrente(self.c, self.u['usuario'], inicio)
        f = s.facturas.get()
        self.assertEqual(f.importe_total, s.prorrateo()[1])

    def test_no_se_activa_sin_datos_fiscales(self):
        self.c.nif = ''
        self.c.save()
        with self.assertRaises(srv.OperacionCliente):
            srv.activar_recurrente(self.c, self.u['usuario'], hoy())

    def test_baja_no_borra_la_deuda_y_eliminacion_logica(self):
        s = pruebas.suscripcion(self.c)
        f = fsrv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        fsrv.emitir(f, enviar=False)
        with self.assertRaises(srv.OperacionCliente):
            srv.eliminar_cliente(self.c, self.u['admin'], 'x')        # primero hay que tramitar la baja
        srv.solicitar_baja(self.c, self.u['usuario'], hoy() - timedelta(days=1), 'Cierre')
        self.c.refresh_from_db(); s.refresh_from_db()
        self.assertEqual((self.c.estado, s.estado), ('BAJA', 'CANCELADA'))
        self.assertEqual(self.c.deuda, Decimal('121.00'))
        srv.eliminar_cliente(self.c, self.u['admin'], 'Petición')
        self.c.refresh_from_db()
        self.assertTrue(self.c.eliminado)
        self.assertEqual(self.c.facturas.count(), 1)

    def test_revision_de_rango_no_reescribe_meses_anteriores(self):
        from facturacion import aprobaciones as apr
        s = pruebas.suscripcion(self.c, inicio=hoy().replace(day=1) - timedelta(days=200))
        efecto = (hoy().replace(day=1) + timedelta(days=40)).replace(day=1)
        rev = srv.registrar_revision(self.c, self.u['usuario'], Decimal('150000'), 'Cuentas anuales', hoy(), efecto)
        self.assertEqual(s.cuota_para(efecto), Decimal('89'))          # sin aprobar todavía
        apr.resolver(rev.solicitud, self.u['admin'], True)
        s.refresh_from_db()
        self.assertEqual(s.cuota_para(efecto), Decimal('119.00'))
        self.assertEqual(s.cuota_para(hoy().replace(day=1)), Decimal('89'))
