from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.test import TestCase

from configuracion.models import PeriodoContable, RegistroAuditoria
from configuracion.servicios import PeriodoCerrado
from facturacion import aprobaciones as apr
from facturacion import servicios as srv
from facturacion.estados import TransicionNoPermitida
from facturacion.fabricas import FabricaFacturaRecurrente, base_desde_total
from facturacion.generacion import generar_mensual
from facturacion.models import Factura
from nucleo import pruebas
from nucleo.fechas import hoy


class FacturacionTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.c = pruebas.cliente(self.tarifas['B'], self.u['usuario'])

    def test_cuota_con_iva_incluido_sin_perder_centimos(self):
        self.assertEqual(base_desde_total(Decimal('89'), 21), Decimal('73.55'))
        f = FabricaFacturaRecurrente().crear_factura(self.c, suscripcion=pruebas.suscripcion(self.c), mes=date(2026, 3, 1))
        self.assertEqual(f.importe_total, Decimal('89.00'))
        self.assertEqual((f.base_imponible, f.total_impuestos), (Decimal('73.55'), Decimal('15.45')))

    def test_prorrateo_por_dias_naturales(self):
        """FR14.2: alta el 15 de diciembre -> 17 de 31 días de 89 € = 48,81 €."""
        s = pruebas.suscripcion(self.c, inicio=date(2026, 12, 15))
        self.assertEqual(s.prorrateo(), (17, Decimal('48.81')))
        self.assertEqual(s.prorrateo(date(2026, 12, 31)), (1, Decimal('2.87')))

    def test_borradores_no_consumen_numero_y_numeracion_correlativa(self):
        b1 = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        b2 = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(200))
        self.assertIsNone(b1.numero)
        srv.emitir(b2, enviar=False)
        srv.emitir(b1, enviar=False)
        b1.refresh_from_db(); b2.refresh_from_db()
        self.assertEqual((b2.numero, b1.numero), (1, 2))
        self.assertTrue(b1.pdf)

    def test_doble_emision_no_crea_otro_numero(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        srv.emitir(f, enviar=False)
        srv.emitir(f, enviar=False)
        self.assertEqual(Factura.objects.exclude(numero=None).count(), 1)

    def test_emitida_no_se_edita_ni_se_borra(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        srv.emitir(f, enviar=False)
        f.refresh_from_db()
        with self.assertRaises(TransicionNoPermitida):
            srv.actualizar_borrador(f, self.u['usuario'], pruebas.lineas(50))
        with self.assertRaises(TransicionNoPermitida):
            srv.borrar_borrador(f, self.u['usuario'])
        with self.assertRaises(TransicionNoPermitida):
            f.cambiar_estado('BORRADOR')

    def test_cambios_de_estado_quedan_auditados(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        srv.emitir(f, enviar=False)
        self.assertTrue(RegistroAuditoria.objects.filter(tipo_operacion='Cambio de estado de factura', valor_nuevo__startswith='Emitida').exists())
        registro = RegistroAuditoria.objects.first()
        registro.valor_nuevo = 'otro'
        with self.assertRaises(PermissionDenied):
            registro.save()

    def test_falta_dato_fiscal_bloquea_la_emision(self):
        self.c.codigo_postal = ''
        self.c.save()
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        with self.assertRaises(srv.DatosIncompletos) as e:
            srv.solicitar_emision(f, self.u['usuario'])
        self.assertIn('Código postal', e.exception.faltan)

    def test_importe_alto_necesita_aprobacion_y_separacion_de_funciones(self):
        f = srv.crear_borrador(self.c, self.u['admin'], pruebas.lineas(2000))
        self.assertEqual(srv.solicitar_emision(f, self.u['admin']), 'PENDIENTE')
        s = f.solicitudes.get()
        self.assertFalse(apr.puede_aprobar(self.u['admin'], s)[0])       # no puede aprobar la suya
        self.assertFalse(apr.puede_aprobar(self.u['usuario'], s)[0])     # un usuario no aprueba
        apr.resolver(s, self.u['admin2'], True, '')
        f.refresh_from_db()
        self.assertEqual(f.estado, 'EMITIDA')
        self.assertIsNotNone(f.numero)

    def test_por_encima_del_umbral_superior_solo_superadmin(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(6000))
        srv.solicitar_emision(f, self.u['usuario'])
        s = f.solicitudes.get()
        self.assertTrue(s.requiere_superadmin)
        self.assertFalse(apr.puede_aprobar(self.u['admin'], s)[0])
        self.assertTrue(apr.puede_aprobar(self.u['super'], s)[0])

    def test_rechazo_exige_comentario_y_devuelve_a_borrador(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(2000))
        srv.solicitar_emision(f, self.u['usuario'])
        s = f.solicitudes.get()
        with self.assertRaises(apr.AprobacionNoPermitida):
            apr.resolver(s, self.u['admin'], False, '')
        apr.resolver(s, self.u['admin'], False, 'Revisa el precio')
        f.refresh_from_db()
        self.assertEqual(f.estado, 'BORRADOR')

    def test_rectificativa_vinculada(self):
        f = srv.crear_borrador(self.c, self.u['admin'], pruebas.lineas(Decimal('190.08')))
        srv.emitir(f, enviar=False)
        f.refresh_from_db()
        rect = srv.crear_rectificativa(f, self.u['admin'], f.importe_total - 23, 'Cuota', 'Rango equivocado')
        self.assertEqual(rect.importe_total, Decimal('-23.00'))
        apr.resolver(rect.solicitudes.get(), self.u['admin2'], True, '')
        rect.refresh_from_db(); f.refresh_from_db()
        self.assertTrue(rect.numero_completo.startswith('R-'))
        self.assertEqual(f.estado, 'RECTIFICADA')

    def test_periodo_cerrado_impide_emitir(self):
        PeriodoContable.objects.create(id_periodo='x', tipo='MENSUAL', fecha_inicio=hoy() - timedelta(days=1),
                                       fecha_fin=hoy() + timedelta(days=1), cerrado=True)
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        with self.assertRaises(PeriodoCerrado):
            srv.solicitar_emision(f, self.u['usuario'])


class GeneracionMensualTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()

    def test_idempotente_y_aislada_ante_fallos(self):
        """NFR10/NFR11: ejecutarla dos veces no duplica y un cliente con fallo no detiene al resto."""
        buenos = [pruebas.cliente(self.tarifas['A'], self.u['usuario'], f'Cliente {i}', f'B1234567{i}') for i in range(3)]
        for c in buenos:
            pruebas.suscripcion(c)
        malo = pruebas.cliente(self.tarifas['A'], None, 'Sin datos', 'B00000000')
        malo.direccion_fiscal = ''
        malo.save()
        pruebas.suscripcion(malo)
        e1 = generar_mensual(date(2026, 5, 1), enviar=False)
        e2 = generar_mensual(date(2026, 5, 1), enviar=False)
        self.assertEqual((e1.total_generadas, e1.total_errores), (3, 1))
        self.assertEqual(e2.total_generadas, 0)
        self.assertEqual(Factura.objects.filter(mes_facturado='2026-05').count(), 3)

    def test_pausa_baja_y_excepciones(self):
        from clientes.models import ExcepcionComercial
        c1 = pruebas.cliente(self.tarifas['B'], None, 'Pausado', 'B11111111')
        s1 = pruebas.suscripcion(c1, estado='PAUSADA', fecha_inicio_pausa=date(2026, 4, 1))
        c2 = pruebas.cliente(self.tarifas['B'], None, 'Con descuento', 'B22222222')
        s2 = pruebas.suscripcion(c2)
        exc = ExcepcionComercial.objects.create(suscripcion=s2, tipo='DESCUENTO', valor=20, motivo='x',
                                                fecha_inicio=date(2026, 5, 1), fecha_fin=date(2026, 5, 31))
        apr.resolver(apr.crear_solicitud('EXCEPCION_COMERCIAL', self.u['usuario'], 'x', excepcion=exc, cliente=c2), self.u['admin'], True)
        c3 = pruebas.cliente(self.tarifas['B'], None, 'De baja', 'B33333333')
        pruebas.suscripcion(c3, fecha_fin=date(2026, 4, 30))
        generar_mensual(date(2026, 5, 1), enviar=False)
        self.assertFalse(Factura.objects.filter(cliente=c1).exists())
        self.assertFalse(Factura.objects.filter(cliente=c3).exists())
        self.assertEqual(Factura.objects.get(cliente=c2).importe_total, Decimal('71.20'))
        self.assertIsNotNone(s1)


class PatronesFacturaTests(TestCase):
    """State y Observer tal y como están en el diagrama de clases con patrones."""

    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.c = pruebas.cliente(self.tarifas['B'], self.u['usuario'])

    def test_cada_estado_admite_solo_sus_operaciones(self):
        from facturacion.estados import ESTADOS
        self.assertTrue(ESTADOS['BORRADOR'].editar(None))
        self.assertTrue(ESTADOS['BORRADOR'].eliminar(None))
        for codigo in ('PENDIENTE_APROBACION', 'EMITIDA', 'VENCIDA', 'PAGADA', 'INCOBRABLE', 'RECTIFICADA', 'ANULADA'):
            self.assertFalse(ESTADOS[codigo].editar(None), codigo)
            self.assertFalse(ESTADOS[codigo].eliminar(None), codigo)
        self.assertFalse(ESTADOS['INCOBRABLE'].puede_pasar_a('PAGADA'))
        for codigo in ('RECTIFICADA', 'ANULADA'):
            self.assertFalse(any(ESTADOS[codigo].puede_pasar_a(e) for e in Factura.Estado.values), codigo)

    def test_el_estado_hace_la_transicion(self):
        f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        srv.emitir(f, enviar=False)
        f.refresh_from_db()
        self.assertEqual(f.obtener_estado(), 'EMITIDA')
        self.assertTrue(f.admite_cobros and f.rectificable and f.anulable and not f.editable)
        self.assertTrue(f.estado_actual.anular(f, 'Error de cliente', self.u['admin']))
        f.refresh_from_db()
        self.assertEqual(f.estado, 'ANULADA')
        self.assertFalse(f.estado_actual.anular(f, 'Otra vez', self.u['admin']))

    def test_observadores_suscritos_y_avisados(self):
        from facturacion.observadores import ObservadorNotificaciones
        self.assertIn(RegistroAuditoria, Factura._observadores)
        self.assertIn(ObservadorNotificaciones, Factura._observadores)
        avisos = []

        class Espia:
            @staticmethod
            def al_cambiar_estado(factura, anterior, nuevo, usuario=None, causa=''):
                avisos.append((anterior, nuevo))

        Factura.suscribir_observador(Espia)
        try:
            f = srv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
            srv.emitir(f, enviar=False)
        finally:
            Factura._observadores.remove(Espia)
        self.assertEqual(avisos, [('BORRADOR', 'EMITIDA')])
