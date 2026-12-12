from datetime import date, timedelta
from decimal import Decimal

from django.test import TestCase

from cobros import servicios as srv
from cobros.pasarelas import StripeAdapter
from configuracion.models import Festivo
from facturacion import servicios as fsrv
from facturacion.models import Envio
from nucleo import pruebas
from nucleo.fechas import hoy


class CobrosTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()
        self.c = pruebas.cliente(self.tarifas['B'], self.u['usuario'])
        self.f = fsrv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        fsrv.emitir(self.f, enviar=False)
        self.f.refresh_from_db()

    def mov(self, ref, importe, concepto='', pagador=''):
        return StripeAdapter().nuevo_cobro(ref, Decimal(importe), hoy(), 'EUR', concepto, pagador)

    def test_conciliacion_por_referencia_marca_pagada(self):
        cobro, nuevo = srv.registrar_movimiento(self.mov('pi_1', '121.00', f'Pago {self.f.numero_completo}'))
        self.f.refresh_from_db()
        self.assertTrue(nuevo)
        self.assertEqual(self.f.estado, 'PAGADA')
        self.assertEqual(cobro.factura, self.f)

    def test_pago_y_vencimiento_avisan_al_responsable(self):
        from usuarios.models import Notificacion
        avisos = Notificacion.objects.filter(usuario=self.u['usuario'], tipo_elemento='FACTURA', id_elemento=self.f.pk)
        self.f.fecha_vencimiento = hoy() - timedelta(days=1)
        self.f.save(update_fields=['fecha_vencimiento'])
        srv.marcar_vencidas(hoy())
        self.assertTrue(avisos.filter(categoria='VENCIMIENTO').exists())
        srv.registrar_movimiento(self.mov('pi_9', '121.00', f'Pago {self.f.numero_completo}'))
        self.assertTrue(avisos.filter(categoria='PAGO').exists())

    def test_evento_duplicado_cuenta_una_vez(self):
        srv.registrar_movimiento(self.mov('pi_2', '121.00', f'Pago {self.f.numero_completo}'))
        _, nuevo = srv.registrar_movimiento(self.mov('pi_2', '121.00', f'Pago {self.f.numero_completo}'))
        self.assertFalse(nuevo)
        self.assertEqual(self.f.cobros.count(), 1)

    def test_importe_distinto_no_marca_pagada(self):
        srv.registrar_movimiento(self.mov('pi_3', '100.00', f'Pago {self.f.numero_completo}'))
        self.f.refresh_from_db()
        self.assertEqual(self.f.estado, 'EMITIDA')
        self.assertTrue(self.f.diferencia_pendiente)

    def test_nunca_elige_al_azar_entre_facturas_iguales(self):
        g = fsrv.crear_borrador(self.c, self.u['usuario'], pruebas.lineas(100))
        fsrv.emitir(g, enviar=False)
        cobro, _ = srv.registrar_movimiento(self.mov('pi_4', '121.00', 'Pago cuota', self.c.razon_social))
        self.assertIsNone(cobro.factura)
        self.assertIn('mismo importe', cobro.sugerencia)

    def test_deshacer_conciliacion(self):
        cobro, _ = srv.registrar_movimiento(self.mov('pi_5', '121.00', f'Pago {self.f.numero_completo}'))
        srv.deshacer_conciliacion(cobro, self.u['admin'], 'Error')
        self.f.refresh_from_db()
        self.assertEqual(self.f.estado, 'EMITIDA')

    def test_pago_manual_exige_justificante(self):
        with self.assertRaises(srv.CobroNoValido):
            srv.registrar_pago_manual(self.f, self.u['usuario'], hoy(), Decimal('121'), 'Transferencia', None)

    def test_disputa_pausa_los_recordatorios(self):
        srv.poner_en_disputa(self.f, self.u['usuario'], 'No reconoce el cargo', hoy() + timedelta(days=7), self.u['usuario'])
        self.f.fecha_vencimiento = hoy()
        self.f.save()
        ej = srv.enviar_recordatorios(hoy())
        self.assertEqual(Envio.objects.filter(tipo='RECORDATORIO').count(), 0)
        self.assertEqual(ej.total_omitidas, 1)

    def test_recordatorio_en_festivo_pasa_al_siguiente_laborable(self):
        Festivo.objects.create(fecha=date(2026, 12, 8), descripcion='Inmaculada')
        self.f.fecha_emision = date(2026, 12, 1)
        self.f.fecha_vencimiento = date(2026, 12, 5)   # sábado
        calendario = [d for d, _, _ in srv.calendario_factura(self.f)]
        self.assertEqual(calendario[0], date(2026, 12, 3))
        self.assertEqual(calendario[1], date(2026, 12, 7))   # lunes
        self.assertEqual(calendario[2], date(2026, 12, 9))   # el 8 es festivo


class PasarelaAdapterTests(TestCase):
    def test_el_adaptador_traduce_el_evento_a_un_cobro(self):
        import json
        from cobros.models import Cobro
        cuerpo = json.dumps({'data': {'object': {'id': 'pi_evt', 'amount': 12100, 'currency': 'eur', 'created': 1767225600,
                                                 'description': 'Pago F-1'}}}).encode()
        pasarela = StripeAdapter()
        self.assertTrue(pasarela.verificar_firma_webhook(cuerpo, pasarela.firmar(cuerpo)))
        self.assertFalse(pasarela.verificar_firma_webhook(cuerpo, 'firma-falsa'))
        cobro = pasarela.cobro_desde_evento(cuerpo)
        self.assertIsInstance(cobro, Cobro)
        self.assertIsNone(cobro.pk)
        self.assertEqual((cobro.referencia_externa, cobro.importe, cobro.origen, cobro.medio),
                         ('pi_evt', Decimal('121.00'), 'STRIPE', 'Tarjeta'))
