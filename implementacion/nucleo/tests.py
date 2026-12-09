from decimal import Decimal

from django.test import SimpleTestCase, override_settings

from nucleo.cifrado import cifrar, descifrar, enmascarar
from nucleo.dinero import a_decimal, calcular_linea, formato_importe, redondear
from nucleo.pdf import DocumentoPDF
from nucleo.validadores import nif_valido


class DineroTests(SimpleTestCase):
    """NFR8: precisión decimal estricta, sin float."""

    def test_redondeo_al_centimo(self):
        self.assertEqual(redondear(Decimal('0.125')), Decimal('0.13'))
        self.assertEqual(redondear('2,675'), Decimal('2.68'))

    def test_linea_con_descuento_e_iva(self):
        self.assertEqual(calcular_linea(3, '19.99', 10, 21), (Decimal('53.97'), Decimal('11.33'), Decimal('65.30')))

    def test_formato_espanol(self):
        self.assertEqual(formato_importe(Decimal('1318.9')), '1.318,90 €')
        self.assertEqual(formato_importe(Decimal('-45')), '−45,00 €')
        self.assertEqual(a_decimal('1.234,56 €'), Decimal('1234.56'))


class ValidadoresTests(SimpleTestCase):
    def test_nif_cif_nie(self):
        self.assertTrue(nif_valido('12345678Z'))
        self.assertFalse(nif_valido('12345678A'))
        self.assertTrue(nif_valido('B12345674'))
        self.assertTrue(nif_valido('X1234567L'))
        self.assertTrue(nif_valido('GB123456789', 'GB'))   # no se asume el formato español (FR5.2)


class CifradoTests(SimpleTestCase):
    @override_settings(CLAVE_CIFRADO='clave-de-prueba')
    def test_ida_y_vuelta_y_mascara(self):
        token = cifrar('sk_test_123456789')
        self.assertNotIn('sk_test', token)
        self.assertEqual(descifrar(token), 'sk_test_123456789')
        self.assertEqual(enmascarar('sk_test_123456789'), 'sk_test_••••••••••789')


class PdfTests(SimpleTestCase):
    def test_pdf_valido_y_determinista(self):
        def generar():
            d = DocumentoPDF(titulo='Prueba')
            d.texto(40, 40, 'Factura con tildes y € ñ', 12, True)
            return d.generar()
        a, b = generar(), generar()
        self.assertTrue(a.startswith(b'%PDF-1.4'))
        self.assertEqual(a, b)
