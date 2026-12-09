from django.test import TestCase

from nucleo import pruebas
from usuarios.models import Usuario


class AccesoTests(TestCase):
    def setUp(self):
        self.tarifas, self.u = pruebas.preparar()

    def test_login_y_bloqueo_tras_cinco_intentos(self):
        for _ in range(5):
            self.client.post('/acceso/', {'correo': 'user@turbineh.com', 'password': 'mala'})
        r = self.client.post('/acceso/', {'correo': 'user@turbineh.com', 'password': 'ClaveSegura2026'})
        self.assertContains(r, 'bloqueada')
        Usuario.objects.filter(pk=self.u['usuario'].pk).update(bloqueado_hasta=None)
        r = self.client.post('/acceso/', {'correo': 'user@turbineh.com', 'password': 'ClaveSegura2026'})
        self.assertEqual(r.status_code, 302)

    def test_usuario_desactivado_no_entra(self):
        Usuario.objects.filter(pk=self.u['usuario'].pk).update(activo=False)
        r = self.client.post('/acceso/', {'correo': 'user@turbineh.com', 'password': 'ClaveSegura2026'})
        self.assertEqual(r.status_code, 200)

    def test_mencion_notifica(self):
        from usuarios.models import Comentario, Notificacion
        from usuarios.servicios import procesar_menciones
        c = Comentario.objects.create(autor=self.u['admin'], texto='Hola @Carlos Usuario, mira esto')
        procesar_menciones(c, self.u['admin'], 'Cliente', None)
        self.assertTrue(Notificacion.objects.filter(usuario=self.u['usuario'], categoria='MENCION').exists())
