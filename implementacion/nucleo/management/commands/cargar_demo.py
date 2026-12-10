"""
Carga datos ficticios de demostración (FR62, NFR18). Todos los nombres, NIF y emails son inventados.

    python manage.py cargar_demo           # solo si la base de datos está vacía
    python manage.py cargar_demo --reset   # borra todo y vuelve a cargar la demo

Las facturas de los últimos meses se generan con los mismos servicios que usa la aplicación
(generación mensual, emisión, conciliación…), con las fechas de cada mes.
"""
import random
import shutil
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management import BaseCommand, call_command
from django.db import transaction
from django.utils import timezone

D = Decimal
CLAVE_DEMO = 'TurbineH2026'


def cif(letra, numero):
    """Genera un CIF válido a partir de 7 dígitos."""
    digitos = f'{numero:07d}'
    pares = sum(int(d) for d in digitos[1::2])
    impares = sum(sum(divmod(int(d) * 2, 10)) for d in digitos[0::2])
    return f'{letra}{digitos}{(10 - (pares + impares) % 10) % 10}'


def instante(d, h=9, m=0):
    return timezone.make_aware(datetime.combine(d, time(h, m)))


class Command(BaseCommand):
    help = 'Carga datos ficticios de demostración.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Borra la base de datos y los documentos antes de cargar.')

    def handle(self, *args, **opciones):
        from clientes.models import Cliente
        settings.TAREAS_SINCRONAS = True
        if opciones['reset']:
            self.stdout.write('Borrando datos anteriores…')
            call_command('flush', interactive=False, verbosity=0)
            for carpeta in ('documentos', 'correos', 'whatsapp', 'copias', 'tmp'):
                shutil.rmtree(settings.VAR_DIR / carpeta, ignore_errors=True)
        elif Cliente.objects.exists():
            self.stderr.write('La base de datos ya tiene datos. Usa --reset para borrarla y cargar la demo.')
            return
        random.seed(2026)
        with transaction.atomic():
            self.configuracion()
            self.usuarios()
            self.clientes()
        self.historico()
        self.extras()
        self.notificaciones()
        from configuracion.procesos import copia_seguridad
        copia_seguridad(None)
        self.stdout.write(self.style.SUCCESS(
            f'Demo cargada. Entra con laura.martin@turbineh.com (administradora), sara.gil@turbineh.com '
            f'(superadministradora) o carlos.ruiz@turbineh.com (usuario). Contraseña: {CLAVE_DEMO}'))

    # ------------------------------------------------------------------ configuración
    def configuracion(self):
        from configuracion.models import (ConexionPasarela, ConfiguracionSistema, Festivo, Impuesto, Moneda, PlantillaMensaje,
                                          TarifaRango)
        from facturacion.models import ProductoCatalogo
        from nucleo.cifrado import cifrar
        ConfiguracionSistema.obtener_instancia()
        for n, p in [('IVA general', 21), ('IVA reducido', 10), ('IVA superreducido', 4), ('Exento', 0)]:
            Impuesto.objects.create(nombre=n, porcentaje=p)
        for c, n, t in [('EUR', 'Euro', '1'), ('USD', 'Dólar estadounidense', '0.92'), ('GBP', 'Libra esterlina', '1.17')]:
            Moneda.objects.create(codigo=c, nombre=n, tipo_cambio=D(t))
        self.tarifas = {}
        inicio = date(2025, 1, 1)
        for nombre, mn, mx, cuota in [('A', 0, 60000, 59), ('B', 60000, 120000, 89), ('C', 120000, 300000, 119), ('D', 300000, None, 149)]:
            self.tarifas[nombre] = TarifaRango.objects.create(nombre=nombre, facturacion_minima=mn, facturacion_maxima=mx,
                                                              cuota_mensual=cuota, fecha_efecto=inicio)
        hoy = timezone.localdate()
        for anio in (hoy.year, hoy.year + 1):
            for m, d, desc in [(1, 1, 'Año Nuevo'), (1, 6, 'Reyes'), (3, 19, 'San José'), (5, 1, 'Fiesta del Trabajo'),
                               (8, 15, 'Asunción'), (10, 12, 'Fiesta Nacional'), (11, 1, 'Todos los Santos'),
                               (12, 6, 'Día de la Constitución'), (12, 8, 'Inmaculada Concepción'), (12, 25, 'Navidad')]:
                Festivo.objects.get_or_create(fecha=date(anio, m, d), defaults={'descripcion': desc})
        for nombre, precio, iva in [('Instalación de horno industrial', 850, 21), ('Mantenimiento trimestral', 120, 21),
                                    ('Revisión de instalación', 320, 21), ('Sustitución de piezas', 45, 21), ('Desplazamiento', 29, 21),
                                    ('Formación (hora)', 60, 21), ('Consultoría (hora)', 75, 21), ('Integración a medida', 1200, 21)]:
            ProductoCatalogo.objects.create(nombre=nombre, precio_unitario=precio, porcentaje_impuesto=iva)
        ConexionPasarela.objects.create(proveedor='STRIPE', entorno='SANDBOX', clave_publicable='pk_test_demo-no-es-real',
                                        api_key_cifrada=cifrar('sk_test_demo-no-es-real'),
                                        webhook_secret_cifrado=cifrar(settings.WEBHOOK_SECRETO_DEFECTO), activa=True)
        ConexionPasarela.objects.create(proveedor='REVOLUT', entorno='SANDBOX')
        textos = {
            ('EMISION_FACTURA', 'es'): ('Tu factura {numero} de TurbineH',
                                        'Hola {contacto}:\n\nTe enviamos la factura {numero} por importe de {importe}, con vencimiento el {vencimiento}. '
                                        'La tienes adjunta en PDF.\n\nSi tienes cualquier duda, escríbenos a {soporte}.\n\nGracias por confiar en TurbineH.'),
            ('EMISION_FACTURA', 'en'): ('Your TurbineH invoice {numero}',
                                        'Hi {contacto},\n\nPlease find attached invoice {numero} for {importe}, due on {vencimiento}.\n\n'
                                        'If you have any questions, write to {soporte}.\n\nThank you for choosing TurbineH.'),
            ('RECORDATORIO_PREVIO', 'es'): ('Tu factura {numero} vence el {vencimiento}',
                                            'Hola {contacto}: te recordamos que la factura {numero} de {importe} vence el {vencimiento}. '
                                            'Si ya la has pagado, no hagas caso de este mensaje. Si tienes cualquier duda escríbenos a {soporte}. Gracias.'),
            ('RECORDATORIO_PREVIO', 'en'): ('Your invoice {numero} is due on {vencimiento}',
                                            'Hi {contacto}, this is a friendly reminder that invoice {numero} for {importe} is due on {vencimiento}. '
                                            'If you have already paid, please ignore this message. Questions: {soporte}.'),
            ('RECORDATORIO_IMPAGO', 'es'): ('Factura {numero} pendiente de pago',
                                            'Hola {contacto}: la factura {numero} de {importe} venció el {vencimiento} y todavía no nos consta el pago. '
                                            '¿Nos ayudas a regularizarla? Si ya la has pagado o hay algún problema, escríbenos a {soporte}.'),
            ('RECORDATORIO_IMPAGO', 'en'): ('Invoice {numero} is overdue',
                                            'Hi {contacto}, invoice {numero} for {importe} was due on {vencimiento} and we have not received the payment yet. '
                                            'If you have already paid or there is any issue, please contact {soporte}.'),
            ('ENVIO_PRESUPUESTO', 'es'): ('Presupuesto {numero} de TurbineH',
                                          'Hola {contacto}:\n\nTe enviamos el presupuesto {numero} por {importe}, válido hasta el {validez}. '
                                          'Para aceptarlo basta con responder a este email.\n\nUn saludo.'),
            ('ENVIO_PRESUPUESTO', 'en'): ('TurbineH quote {numero}', 'Hi {contacto},\n\nAttached is quote {numero} for {importe}, valid until {validez}. Just reply to accept it.'),
            ('DISPUTA_RESUELTA', 'es'): ('Hemos revisado la factura {numero}', 'Hola {contacto}: hemos revisado la factura {numero}. {responsable} se pondrá en contacto contigo. Soporte: {soporte}.'),
            ('DISPUTA_RESUELTA', 'en'): ('We have reviewed invoice {numero}', 'Hi {contacto}, we have reviewed invoice {numero}. {responsable} will contact you. Support: {soporte}.'),
            ('INVITACION_USUARIO', 'es'): ('Te han invitado a la facturación de TurbineH', 'Hola {nombre}:\n\nCrea tu contraseña aquí (el enlace caduca en 1 hora):\n{enlace}'),
            ('INVITACION_USUARIO', 'en'): ('You have been invited to TurbineH billing', 'Hi {nombre},\n\nCreate your password here (link valid for 1 hour):\n{enlace}'),
            ('RECUPERACION_PASSWORD', 'es'): ('Recupera tu contraseña', 'Hola {nombre}:\n\nPara elegir una contraseña nueva entra aquí (caduca en 1 hora):\n{enlace}\n\nSi no lo has pedido tú, ignora este mensaje.'),
            ('RECUPERACION_PASSWORD', 'en'): ('Reset your password', 'Hi {nombre},\n\nTo choose a new password go to (valid for 1 hour):\n{enlace}'),
        }
        for (tipo, idioma), (asunto, cuerpo) in textos.items():
            PlantillaMensaje.objects.create(tipo_evento=tipo, idioma=idioma, canal='EMAIL', asunto=asunto, cuerpo=cuerpo)
        for tipo, cuerpo in [('EMISION_FACTURA', 'TurbineH: te hemos enviado por email la factura {numero} de {importe}, vence el {vencimiento}. Dudas: {soporte}'),
                             ('RECORDATORIO_PREVIO', 'TurbineH: la factura {numero} de {importe} vence el {vencimiento}. Dudas: {soporte}'),
                             ('RECORDATORIO_IMPAGO', 'TurbineH: la factura {numero} de {importe} está pendiente de pago desde el {vencimiento}. Dudas: {soporte}')]:
            PlantillaMensaje.objects.create(tipo_evento=tipo, idioma='es', canal='WHATSAPP', cuerpo=cuerpo)

    # ------------------------------------------------------------------ usuarios
    def usuarios(self):
        from usuarios.models import Usuario
        U = Usuario.objects
        hace = timezone.now() - timedelta(days=400)
        self.sara = U.create_user('sara.gil@turbineh.com', 'Sara Gil', CLAVE_DEMO, rol='SUPERADMIN', puede_gestionar_usuarios=True, fecha_alta=hace)
        self.laura = U.create_user('laura.martin@turbineh.com', 'Laura Martín', CLAVE_DEMO, rol='ADMIN', puede_gestionar_usuarios=True,
                                   fecha_alta=hace, telefono='+34600111222')
        self.jorge = U.create_user('jorge.perez@turbineh.com', 'Jorge Pérez', CLAVE_DEMO, rol='ADMIN', fecha_alta=hace)
        self.carlos = U.create_user('carlos.ruiz@turbineh.com', 'Carlos Ruiz', CLAVE_DEMO, rol='USUARIO', fecha_alta=hace)
        self.ana = U.create_user('ana.lopez@turbineh.com', 'Ana López', CLAVE_DEMO, rol='USUARIO', fecha_alta=hace)
        U.create_user('marta.gomez@turbineh.com', 'Marta Gómez', None, rol='USUARIO', invitacion_pendiente=True,
                      fecha_invitacion=timezone.now() - timedelta(days=4))
        U.create_user('luis.sanz@turbineh.com', 'Luis Sanz', CLAVE_DEMO, rol='USUARIO', activo=False, motivo_desactivacion='Ha dejado la empresa',
                      fecha_alta=hace)
        for u, dias in ((self.laura, 0), (self.sara, 1), (self.jorge, 0), (self.carlos, 0), (self.ana, 6)):
            u.last_login = timezone.now() - timedelta(days=dias, hours=1)
            u.save(update_fields=['last_login'])

    # ------------------------------------------------------------------ clientes
    def clientes(self):
        from clientes.models import Cliente, ClienteEtiqueta, ContactoCliente
        hoy = timezone.localdate()
        datos = [
            # clave, nombre comercial, razón social, letra, nº, dirección, cp, ciudad, sector, rango, responsable, contacto, email, teléfono, wa, etiquetas, idioma, país, moneda
            ('panaderia', 'Panadería Lucía S.L.', 'Panadería Lucía S.L.', 'B', 1234567, 'C/ Mayor 12', '28013', 'Madrid', 'Alimentación', 'B', 'laura',
             'María Lucía Gómez', 'facturacion@panaderialucia.es', '+34612345678', True, 'Obrador, Madrid centro', 'es', 'ES', 'EUR'),
            ('talleres', 'Talleres Norte S.A.', 'Talleres Norte S.A.', 'A', 8765432, 'Polígono Ibarrekolanda 4', '48015', 'Bilbao', 'Industria', 'C', 'carlos',
             'Iñaki Etxeberria', 'facturas@rebote.test', '+34688776655', False, 'Estratégico', 'es', 'ES', 'EUR'),
            ('clinica', 'Clínica Dental Sonrisa', 'Clínica Dental Sonrisa S.L.', 'B', 2345678, 'Av. del Puerto 88', '46023', 'Valencia', 'Salud', 'D', 'laura',
             'Elena Navarro', 'info@clinicasonrisa.es', '+34655443322', False, 'Partner', 'es', 'ES', 'EUR'),
            ('gestoria', 'Gestoría Ortega S.L.', 'Gestoría Ortega S.L.', 'B', 3456789, 'C/ Sierpes 40', '41004', 'Sevilla', 'Servicios', 'B', 'ana',
             'Rafael Ortega', 'administracion@gestoriaortega.es', '+34644332211', True, '', 'es', 'ES', 'EUR'),
            ('hotel', 'Hotel Mirador S.L.', 'Hotel Mirador S.L.', 'B', 4567890, 'Paseo Marítimo 15', '29016', 'Málaga', 'Hostelería', 'C', 'carlos',
             'Carmen Ruiz', 'contabilidad@hotelmirador.es', '+34633221100', False, 'Estratégico', 'es', 'ES', 'EUR'),
            ('academia', 'Academia Lumen', 'Lumen Formación S.L.', 'B', 5678901, 'C/ Recogidas 22', '18005', 'Granada', 'Educación', 'A', 'ana',
             'Pablo Lumen', 'pablo@academialumen.es', '+34622110099', False, 'Beta', 'es', 'ES', 'EUR'),
            ('floristeria', 'Floristería Jazmín', 'Floristería Jazmín S.L.', 'B', 6789012, 'C/ Fuencarral 101', '28004', 'Madrid', 'Comercio', 'A', None,
             'Rosa Jazmín', 'rosa@floristeriajazmin.es', '+34611009988', True, '', 'es', 'ES', 'EUR'),
            ('atlas', 'Construcciones Atlas S.A.', 'Construcciones Atlas S.A.', 'A', 7890123, 'Camino de las Torres 7', '50008', 'Zaragoza', 'Construcción', 'D', 'laura',
             'Javier Atlas', 'pagos@construccionesatlas.es', '+34699887766', False, 'Estratégico', 'es', 'ES', 'EUR'),
            ('optica', 'Óptica Vega', 'Óptica Vega S.L.', 'B', 8901234, 'Gran Vía 3', '30004', 'Murcia', 'Comercio', 'A', 'jorge',
             'Lucía Vega', 'lucia@opticavega.es', '+34688112233', False, '', 'es', 'ES', 'EUR'),
            ('bar', 'Bar El Puerto', 'Hostelería El Puerto S.L.', 'B', 9012345, 'Muelle Pesquero s/n', '11006', 'Cádiz', 'Hostelería', 'A', 'jorge',
             'Manolo Puerto', 'barelpuerto@correo.es', '', False, '', 'es', 'ES', 'EUR'),
            ('kiosko', 'Kiosko Central', 'Kiosko Central S.L.', 'B', 1122334, 'Plaza Mayor 1', '28012', 'Madrid', 'Comercio', 'A', 'laura',
             'Antonio Central', 'kioskocentral@correo.es', '', False, '', 'es', 'ES', 'EUR'),
            ('estudio', 'Lucía Fernández Estudio', 'Lucía Fernández Estudio S.L.', 'B', 9988776, 'C/ Provença 200', '', 'Barcelona', 'Servicios', 'A', 'carlos',
             'Lucía Fernández', 'hola@luciafernandez.studio', '+34677889900', False, 'Beta', 'es', 'ES', 'EUR'),
            ('transportes', 'Transportes Ibéricos', 'Transportes Ibéricos S.L.', 'B', 3344556, 'Ctra. de Burgos km 3', '47009', 'Valladolid', 'Transporte', 'C', 'jorge',
             'Marta Ibáñez', 'facturas@transportesibericos.es', '+34666554433', True, '', 'es', 'ES', 'EUR'),
            ('northwind', 'Northwind Analytics', 'Northwind Analytics Ltd', 'GB', 0, '221 Baker Street', 'NW1 6XE', 'London', 'Tecnología', 'B', 'jorge',
             'Oliver Smith', 'accounts@northwind-analytics.co.uk', '+447700900123', False, 'Partner', 'en', 'GB', 'GBP'),
        ]
        usuarios = {'laura': self.laura, 'carlos': self.carlos, 'ana': self.ana, 'jorge': self.jorge, None: None}
        self.c = {}
        for (clave, nc, rs, letra, num, dire, cp, ciudad, sector, rango, resp, contacto, email, tel, wa, etq, idioma, pais, moneda) in datos:
            nif = 'GB123456789' if letra == 'GB' else cif(letra, num)
            c = Cliente.objects.create(nombre_comercial=nc, razon_social=rs, nif=nif, direccion_fiscal=dire, codigo_postal=cp, ciudad=ciudad,
                                       pais=pais, moneda=moneda, idioma=idioma, sector=sector, tarifa_rango=self.tarifas[rango],
                                       responsable=usuarios[resp], creado_por=self.laura,
                                       fecha_alta=instante(hoy - timedelta(days=random.randint(300, 640)), 11))
            ContactoCliente.objects.create(cliente=c, nombre=contacto, email=email, telefono=tel, funcion='FACTURACION', idioma=idioma,
                                           consiente_whatsapp=wa, cargo='Gerente' if clave in ('panaderia', 'gestoria') else 'Administración')
            for e in [x.strip() for x in etq.split(',') if x.strip()]:
                ClienteEtiqueta.objects.create(cliente=c, etiqueta=e)
            self.c[clave] = c
        ContactoCliente.objects.create(cliente=self.c['panaderia'], nombre='Pedro Gómez', email='pedro@panaderialucia.es', telefono='+34699112233',
                                       funcion='CONTRATACION', cargo='Encargado del obrador')

    # ------------------------------------------------------------------ histórico de facturación
    def historico(self):
        from clientes.models import Suscripcion
        from cobros.models import Cobro
        from cobros.servicios import conciliar, marcar_vencidas
        from configuracion.models import PeriodoContable
        from configuracion.procesos import asegurar_periodos
        from facturacion.generacion import generar_mensual
        from facturacion.models import Envio, Factura
        from facturacion.servicios import crear_borrador, emitir
        from nucleo.fechas import primer_dia, sumar_meses, ultimo_dia
        hoy = timezone.localdate()
        actual = primer_dia(hoy)
        meses = [sumar_meses(actual, -i) for i in range(6, -1, -1)]
        inicio = sumar_meses(actual, -14)
        subs = {}
        for clave, c in self.c.items():
            if clave in ('floristeria',):
                continue
            subs[clave] = Suscripcion.objects.create(cliente=c, plan='Pro', cuota_mensual=c.tarifa_rango.cuota_mensual,
                                                     dia_vencimiento=20 if clave == 'optica' else 5,
                                                     fecha_inicio=inicio.replace(day=1), estado='ACTIVA', prorrata_emitida=True)
        self.subs = subs
        pagar_no = {('panaderia', -1), ('panaderia', 0), ('bar', -2), ('bar', -1), ('bar', 0), ('estudio', 0), ('gestoria', 0),
                    ('atlas', 0), ('hotel', 0), ('northwind', 0), ('transportes', 0), ('optica', 0)}
        recurrentes = {}
        for i, mes in enumerate(meses):
            rel = i - (len(meses) - 1)
            if rel == -1:   # Academia Lumen pausa desde el mes pasado
                s = subs['academia']
                s.estado, s.fecha_inicio_pausa = 'PAUSADA', mes
                s.fecha_reactivacion_prevista = hoy + timedelta(days=3)
                s.motivo_pausa = 'Cierre temporal del local por reforma'
                s.save()
            if mes == meses[2]:   # Lucía Fernández Estudio se da de alta más tarde
                pass
            datos_estudio = self.c['estudio']
            if rel >= -5 and not datos_estudio.codigo_postal:
                datos_estudio.codigo_postal = '08036'
                datos_estudio.save()
            generar_mensual(mes, None, enviar=False)
            for f in Factura.objects.filter(mes_facturado=f'{mes:%Y-%m}', tipo='RECURRENTE').select_related('cliente'):
                recurrentes[(f.cliente_id, rel)] = f
            # Facturas puntuales de cada mes, emitidas en orden cronológico
            if rel == -3:
                self._puntual('transportes', mes.replace(day=9), [('Integración a medida', 1, 1200, 0)], pagar=True)
            if rel == -2:
                self._puntual('hotel', mes.replace(day=14), [('Revisión de instalación', 1, 320, 0), ('Desplazamiento', 1, 29, 0)], pagar=True)
            if rel == -1:
                self.atlas_puntual = self._puntual('atlas', mes.replace(day=17), [('Instalación de horno industrial', 1, 850, 0),
                                                                                    ('Mantenimiento trimestral', 1, 120, 0), ('Desplazamiento', 1, 55, 0)])
                self.hotel_disputa = self._puntual('hotel', mes.replace(day=20), [('Formación (hora)', 5, 60, 0), ('Consultoría (hora)', 1, 112.5, 0)])
            if rel == -6:   # Kiosko Central se da de baja
                pass
            if rel == -4:
                s = subs['kiosko']
                s.fecha_fin, s.estado, s.motivo_baja = ultimo_dia(mes), 'CANCELADA', 'Cierre del negocio'
                s.save()
                k = self.c['kiosko']
                k.estado, k.fecha_baja, k.motivo_baja = 'BAJA', ultimo_dia(mes), 'Cierre del negocio'
                k.save()
        self.estudio_falta_cp()
        # Pagos y envíos con sus fechas
        for (cliente_id, rel), f in sorted(recurrentes.items(), key=lambda x: x[1].numero):
            clave = next(k for k, c in self.c.items() if c.pk == cliente_id)
            Envio.objects.create(factura=f, tipo='FACTURA', canal='EMAIL', destinatario=f.cliente.contacto_principal.email,
                                 fecha_envio=instante(f.fecha_emision, 9, 5), exitoso=clave != 'talleres' or rel < 0,
                                 estado='ENVIADO' if clave != 'talleres' or rel < 0 else 'FALLIDO',
                                 detalle_error='' if clave != 'talleres' or rel < 0 else 'El servidor de rebote.test ha rechazado el mensaje (rebote).')
            if (clave, rel) in pagar_no or clave == 'academia' and rel >= -1:
                continue
            if rel == 0 and clave in ('clinica',):
                continue
            dia = f.fecha_emision + timedelta(days=random.randint(1, 6))
            if dia > hoy:
                continue
            self._cobro(f, dia, 'STRIPE' if clave != 'transportes' else 'REVOLUT')
        marcar_vencidas(hoy)
        # Recordatorios enviados a la factura vencida de Panadería Lucía
        vencida = recurrentes.get((self.c['panaderia'].pk, -1))
        if vencida:
            for d, et in [(vencida.fecha_vencimiento - timedelta(days=2), 'Amistoso · día 3'), (vencida.fecha_vencimiento, 'Al vencimiento'),
                          (vencida.fecha_vencimiento + timedelta(days=3), 'Tras el vencimiento')]:
                if d <= hoy:
                    Envio.objects.create(factura=vencida, tipo='RECORDATORIO', canal='EMAIL', destinatario='facturacion@panaderialucia.es',
                                         fecha_envio=instante(d), exitoso=True, estado='ENVIADO', etiqueta=et)
        self.recurrentes = recurrentes
        asegurar_periodos(10)
        for p in PeriodoContable.objects.filter(fecha_fin__lt=sumar_meses(actual, -1)):
            p.cerrado, p.fecha_cierre, p.cerrado_por = True, instante(p.fecha_fin + timedelta(days=5), 10), self.laura
            p.save()
        Cobro  # noqa: B018

    def estudio_falta_cp(self):
        """Lucía Fernández Estudio se queda sin código postal para mostrar el error guiado al emitir."""
        c = self.c['estudio']
        c.codigo_postal = ''
        c.save()

    def _puntual(self, clave, fecha, lineas, pagar=False):
        from facturacion.servicios import crear_borrador, emitir
        c = self.c[clave]
        if not c.codigo_postal:
            c.codigo_postal = '08036'
            c.save()
        f = crear_borrador(c, self.laura if c.responsable is None else c.responsable,
                           [{'concepto': n, 'cantidad': D(q), 'precio_unitario': D(str(p)), 'porcentaje_descuento': D(d),
                             'porcentaje_impuesto': D(21)} for n, q, p, d in lineas], fecha=fecha, fecha_vencimiento=fecha + timedelta(days=15))
        emitir(f, None, enviar=False, fecha=fecha)
        f.refresh_from_db()
        from facturacion.models import Envio
        Envio.objects.create(factura=f, tipo='FACTURA', canal='EMAIL', destinatario=c.contacto_principal.email, fecha_envio=instante(fecha, 10),
                             exitoso=True, estado='ENVIADO')
        if pagar:
            self._cobro(f, fecha + timedelta(days=8), 'REVOLUT')
        return f

    def _cobro(self, f, dia, origen):
        from cobros.models import Cobro
        from cobros.servicios import conciliar
        ref = ('pi_' if origen == 'STRIPE' else 'TRF-') + ''.join(random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ0123456789') for _ in range(12))
        cobro = Cobro.objects.create(referencia_externa=ref, origen=origen, fecha_cobro=dia, importe=f.importe_total, moneda=f.moneda,
                                     concepto=f'Pago {f.numero_completo}', pagador=f.cliente.razon_social,
                                     medio='Tarjeta' if origen == 'STRIPE' else 'Transferencia')
        conciliar(cobro, [f], None, 'Referencia de la factura en el concepto')
        Cobro.objects.filter(pk=cobro.pk).update(fecha_conciliacion=instante(dia, 9, 30))

    # ------------------------------------------------------------------ incidencias, presupuestos, aprobaciones…
    def extras(self):
        from clientes.models import ExcepcionComercial, RevisionRango
        from clientes.servicios import crear_delegacion, registrar_revision, solicitar_excepcion
        from cobros.pasarelas import obtener_pasarela
        from cobros.servicios import abrir_incidencia, registrar_movimiento
        from configuracion.servicios import auditar
        from facturacion.aprobaciones import crear_solicitud, resolver
        from facturacion.fabricas import FabricaFacturaRectificativa
        from facturacion.models import Factura, SolicitudAprobacion
        from facturacion.servicios import (crear_borrador, crear_presupuesto, crear_rectificativa, emitir, enviar_factura,
                                           responder_presupuesto, solicitar_cierre_deuda)
        from usuarios.models import AlertaCorporativa, Comentario, DocumentoAdjunto
        from nucleo.fechas import primer_dia, sumar_meses
        hoy = timezone.localdate()
        c = self.c
        # Envío real de la factura de este mes de Talleres Norte: rebota y abre una incidencia de entrega
        f_talleres = self.recurrentes.get((c['talleres'].pk, 0))
        if f_talleres:
            enviar_factura(f_talleres, None, reintento=True)
        # Disputa de Hotel Mirador
        inc = abrir_incidencia(self.carlos, 'El cliente no reconoce el cargo de noviembre',
                               'El cliente dice que la formación de noviembre no se impartió completa y pide el detalle del servicio.',
                               self.carlos, 'ALTA', factura=self.hotel_disputa, es_disputa=True, fecha_revision=hoy + timedelta(days=6))
        for autor, texto, dias in [(self.carlos, 'He llamado al cliente: dice que el servicio no se prestó completo.', 6),
                                   (self.ana, 'Adjunto el parte de trabajo firmado. @Carlos Ruiz ¿se lo reenvías?', 5),
                                   (self.carlos, 'Reenviado. Esperamos respuesta antes de la fecha de revisión.', 3)]:
            Comentario.objects.create(autor=autor, incidencia=inc, texto=texto, fecha_creacion=timezone.now() - timedelta(days=dias))
        DocumentoAdjunto.objects.create(usuario=self.ana, incidencia=inc, nombre_archivo='parte_trabajo_firmado.pdf', formato='PDF',
                                        tipo='DOCUMENTO_FIRMADO', tamano_bytes=245000,
                                        archivo=ContentFile(self._pdf_simple('Parte de trabajo firmado'), name='parte_trabajo_firmado.pdf'))
        abrir_incidencia(self.ana, 'Datos fiscales incorrectos en una factura', 'El cliente indica que la dirección fiscal ha cambiado.',
                         self.ana, 'MEDIA', cliente=c['talleres'])
        abrir_incidencia(self.laura, 'Pide cambiar el día de vencimiento', 'Quiere pagar el día 15 porque cobra a mitad de mes.',
                         self.laura, 'MEDIA', cliente=c['academia'])
        abrir_incidencia(self.jorge, 'Duda sobre el IVA aplicado', 'Pregunta si le corresponde el IVA reducido.', self.jorge, 'BAJA', cliente=c['optica'])
        # Comentarios en la ficha de Panadería Lucía
        for autor, texto, dias, restr in [(self.carlos, 'Ojo con los descuentos, ya tuvo uno en 2025.', 36, True),
                                          (self.laura, 'Prefiere que le llamemos por la mañana.', 27, False),
                                          (self.ana, '@Laura Martín pagará la de noviembre por transferencia la semana que viene.', 2, False)]:
            Comentario.objects.create(autor=autor, cliente=c['panaderia'], texto=texto, restringido_solo_admin=restr,
                                      fecha_creacion=timezone.now() - timedelta(days=dias))
        DocumentoAdjunto.objects.create(usuario=self.laura, cliente=c['panaderia'], nombre_archivo='contrato_firmado.pdf', formato='PDF',
                                        tipo='DOCUMENTO_FIRMADO', tamano_bytes=1200000,
                                        archivo=ContentFile(self._pdf_simple('Contrato firmado'), name='contrato_firmado.pdf'))
        # Facturas puntuales de este mes
        gestoria1 = crear_borrador(c['gestoria'], self.ana, [{'concepto': 'Consultoría (hora)', 'cantidad': D(1), 'precio_unitario': D('73.55'),
                                                              'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                                   fecha=hoy - timedelta(days=4), fecha_vencimiento=hoy + timedelta(days=1))
        emitir(gestoria1, self.ana, enviar=False, fecha=hoy - timedelta(days=4))
        gestoria2 = crear_borrador(c['gestoria'], self.ana, [{'concepto': 'Desplazamiento', 'cantidad': D(1), 'precio_unitario': D('46.45'),
                                                              'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                                   fecha=hoy - timedelta(days=4), fecha_vencimiento=hoy + timedelta(days=1))
        emitir(gestoria2, self.ana, enviar=False, fecha=hoy - timedelta(days=4))
        crear_borrador(c['clinica'], self.laura, [{'concepto': 'Revisión de instalación', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                  {'concepto': 'Sustitución de piezas', 'cantidad': D(4), 'precio_unitario': D(45), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                       notas='Pendiente de confirmar las piezas con la clínica.')
        crear_borrador(c['estudio'], self.carlos, [{'concepto': 'Formación (hora)', 'cantidad': D(3), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        # Factura de importe alto esperando a la superadministradora
        alta = crear_borrador(c['atlas'], self.ana, [{'concepto': 'Integración a medida', 'cantidad': D(5), 'precio_unitario': D(1200), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                     {'concepto': 'Formación (hora)', 'cantidad': D(16), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        from facturacion.servicios import solicitar_emision
        solicitar_emision(alta, self.ana)
        # Rectificativa ya emitida (Hotel Mirador) y otra pendiente (Talleres Norte)
        pagada_hotel = Factura.objects.filter(cliente=c['hotel'], tipo='RECURRENTE', estado='PAGADA').order_by('fecha').first()
        rect = FabricaFacturaRectificativa().crear_factura(c['hotel'], self.ana, original=pagada_hotel, importe_correcto=pagada_hotel.importe_total - 45,
                                                           motivo='Se aplicó mal el descuento pactado del primer trimestre.')
        s = crear_solicitud('RECTIFICATIVA', self.ana, rect.motivo, cliente=c['hotel'], factura=rect, importe=rect.importe_total,
                            valor_texto='−45,00 €', datos={'original': pagada_hotel.numero_completo})
        rect.cambiar_estado('PENDIENTE_APROBACION', self.ana)
        resolver(s, self.laura, True, 'Correcto, revisado con el contrato.')
        pagada_talleres = Factura.objects.filter(cliente=c['talleres'], tipo='RECURRENTE', estado='PAGADA').order_by('-fecha').first()
        crear_rectificativa(pagada_talleres, self.carlos, pagada_talleres.importe_total - 23, 'Cuota', 'Se aplicó la tarifa del rango C cuando le correspondía la del B.')
        # Incobrable pendiente (Bar El Puerto)
        vencida_bar = Factura.objects.filter(cliente=c['bar'], estado='VENCIDA').order_by('fecha').first()
        if vencida_bar:
            solicitar_cierre_deuda(vencida_bar, self.jorge, 'INCOBRABLE', 'El local lleva cerrado dos meses y no responde a ningún contacto.')
        # Excepciones comerciales: una aprobada (Academia Lumen) y un descuento pendiente (Clínica Dental)
        exc = solicitar_excepcion(self.subs['academia'], self.ana, 'MES_GRATIS', None, sumar_meses(primer_dia(hoy), 2) - timedelta(days=1),
                                  'Compensación por la incidencia del verano.', desde=sumar_meses(primer_dia(hoy), 1))
        resolver(exc.solicitud, self.laura, True, 'De acuerdo.')
        solicitar_excepcion(self.subs['clinica'], self.carlos, 'DESCUENTO', D(20), sumar_meses(primer_dia(hoy), 4) - timedelta(days=1),
                            'Ha abierto una segunda consulta y se ha negociado un descuento durante el primer trimestre para que siga con nosotros.')
        # Vencimiento especial (Óptica Vega)
        crear_solicitud('VENCIMIENTO_ESPECIAL', self.jorge, 'Cobra a final de mes: pide pagar el día 20.', cliente=c['optica'],
                        suscripcion=self.subs['optica'], valor_texto='20', datos={'dia': 20})
        # Revisiones de rango: la mayoría hechas este año; Gestoría Ortega pendiente de aprobar
        for clave in ('panaderia', 'clinica', 'atlas', 'transportes', 'northwind', 'bar'):
            RevisionRango.objects.create(cliente=c[clave], tarifa_rango_anterior=c[clave].tarifa_rango, tarifa_rango_nueva=c[clave].tarifa_rango,
                                         facturacion_anual=c[clave].tarifa_rango.facturacion_minima + 10000, fuente_dato='Cuentas anuales',
                                         fecha_revision=hoy - timedelta(days=random.randint(5, 40)), fecha_efecto=sumar_meses(primer_dia(hoy), 1),
                                         cuota_anterior=c[clave].tarifa_rango.cuota_mensual, cuota_nueva=c[clave].tarifa_rango.cuota_mensual,
                                         aplicada=True, creada_por=self.laura)
        registrar_revision(c['gestoria'], self.laura, D(134500), 'Cuentas anuales', hoy - timedelta(days=30), sumar_meses(primer_dia(hoy), 1))
        # Solicitudes ya resueltas
        s = crear_solicitud('DESCUENTO_FACTURA', self.carlos, 'Descuento por volumen en una factura puntual.', cliente=c['hotel'],
                            importe=D('2400'), valor_texto='2.400,00 €')
        resolver(s, self.laura, True, 'Aprobado.')
        s = crear_solicitud('VENCIMIENTO_ESPECIAL', self.laura, 'Quiere pagar el día 25.', cliente=c['talleres'], suscripcion=self.subs['talleres'],
                            valor_texto='25', datos={'dia': 5})
        resolver(s, self.jorge, False, 'Preferimos mantener el día 5: ya tiene pagos atrasados.')
        # Presupuestos
        p1 = crear_presupuesto(c['panaderia'], self.ana, [{'concepto': 'Instalación de horno industrial', 'cantidad': D(1), 'precio_unitario': D(850), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                          {'concepto': 'Mantenimiento trimestral', 'cantidad': D(2), 'precio_unitario': D(120), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=19), 'Plazo de ejecución: 2 semanas desde la aceptación.')
        p1.estado, p1.fecha_envio = 'ENVIADO', hoy - timedelta(days=11)
        p1.save()
        p2 = crear_presupuesto(c['hotel'], self.carlos, [{'concepto': 'Integración a medida', 'cantidad': D(2), 'precio_unitario': D(1200), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=22))
        p2.estado, p2.fecha_envio = 'ENVIADO', hoy - timedelta(days=8)
        p2.save()
        responder_presupuesto(p2, self.carlos, True, ContentFile(self._pdf_simple('Aceptación del presupuesto'), name='aceptacion_email.pdf'))
        p3 = crear_presupuesto(c['talleres'], self.carlos, [{'concepto': 'Revisión de instalación', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=20))
        p3.estado, p3.fecha_envio = 'ENVIADO', hoy - timedelta(days=10)
        p3.save()
        responder_presupuesto(p3, self.carlos, False, ContentFile(self._pdf_simple('Rechazo del presupuesto'), name='rechazo_email.pdf'))
        p4 = crear_presupuesto(c['clinica'], self.laura, [{'concepto': 'Revisión de instalación', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                          {'concepto': 'Sustitución de piezas', 'cantidad': D(4), 'precio_unitario': D(45), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                          {'concepto': 'Desplazamiento', 'cantidad': D(1), 'precio_unitario': D(29), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=30))
        p4.estado, p4.fecha_envio = 'ENVIADO', hoy - timedelta(days=2)
        p4.save()
        crear_presupuesto(c['academia'], self.ana, [{'concepto': 'Formación (hora)', 'cantidad': D(4), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        # Cobros que llegan por la pasarela y no se pueden conciliar solos
        stripe, revolut = obtener_pasarela('STRIPE'), obtener_pasarela('REVOLUT')
        for cobro in [stripe.nuevo_cobro('pi_3QX9aKdemo01', D('145.20'), hoy - timedelta(days=1), 'EUR', 'Pago facturas', 'Gestoria Ortega SL'),
                      revolut.nuevo_cobro('TRF-88213', D('300.00'), hoy - timedelta(days=2), 'EUR', 'Transferencia', 'J. Martínez'),
                      stripe.nuevo_cobro('pi_3QW1bTdemo02', D('59.00'), hoy - timedelta(days=2), 'EUR', 'Pago cuota', '')]:
            registrar_movimiento(cobro)
        # Delegación temporal: Ana López está de vacaciones
        crear_delegacion(self.ana, self.laura, hoy - timedelta(days=8), hoy + timedelta(days=3),
                         list(c_ for c_ in self.c.values() if c_.responsable == self.ana), self.laura)
        # Alertas corporativas
        for nombre, cond, valor, dest, canales, activa in [
                ('Factura vencida más de 30 días', 'FACTURA_VENCIDA_DIAS', 30, [self.laura, self.jorge], ['INTERNO', 'EMAIL'], True),
                ('Cobro sin conciliar más de 2 días', 'COBRO_SIN_CONCILIAR_DIAS', 2, [self.laura], ['INTERNO'], True),
                ('Error en un proceso automático', 'PROCESO_FALLIDO', 0, [self.sara], ['INTERNO', 'EMAIL', 'WHATSAPP'], True),
                ('Cliente con más de 500 € pendientes', 'DEUDA_CLIENTE_SUPERIOR', 500, [self.laura, self.jorge], ['INTERNO'], True),
                ('Tres fallos de envío', 'FALLOS_ENVIO', 3, [self.laura], ['INTERNO'], False)]:
            a = AlertaCorporativa.objects.create(nombre=nombre, condicion=cond, valor_umbral=valor, canales=canales, activa=activa, creada_por=self.sara)
            a.destinatarios.set(dest)
        auditar(self.sara, 'Configuración', 'Umbrales · Necesita administrador desde', '800.00', '1000.00')
        ExcepcionComercial  # noqa: B018
        SolicitudAprobacion  # noqa: B018

    def _pdf_simple(self, titulo):
        from nucleo.pdf import DocumentoPDF, dibujar_simbolo
        pdf = DocumentoPDF(titulo=titulo)
        dibujar_simbolo(pdf, 48, 40, 30)
        pdf.texto(48, 110, titulo, 18, True)
        pdf.texto(48, 140, 'Documento de ejemplo de la demostración (datos ficticios).', 10, False, '#5a5f66')
        return pdf.generar()

    # ------------------------------------------------------------------ notificaciones de ejemplo
    def notificaciones(self):
        from usuarios.models import Notificacion
        Notificacion.objects.all().delete()
        c = self.c
        ahora = timezone.now()
        f_panaderia = self.recurrentes.get((c['panaderia'].pk, -1))
        f_talleres = self.recurrentes.get((c['talleres'].pk, 0))
        from facturacion.models import SolicitudAprobacion
        exc = SolicitudAprobacion.objects.filter(tipo='EXCEPCION_COMERCIAL', estado='APROBADA').first()
        datos = [
            (self.laura, 'Ana López te ha mencionado', 'Panadería Lucía S.L.', 'MENCION', ('CLIENTE', c['panaderia'].pk), 12 / 60, 'NO_LEIDA'),
            (self.laura, f'Talleres Norte ha pagado', 'Stripe', 'PAGO', ('FACTURA', f_talleres.pk) if f_talleres else ('CLIENTE', c['talleres'].pk), 1, 'NO_LEIDA'),
            (self.laura, 'Nueva solicitud: Descuento del 20 % para Clínica Dental Sonrisa', 'Carlos Ruiz · −20 %', 'APROBACION', None, 3, 'NO_LEIDA'),
            (self.laura, 'Aprobada la excepción de Academia Lumen', 'Mes gratis', 'APROBACION', ('SOLICITUD_APROBACION', exc.pk) if exc else None, 5, 'LEIDA'),
            (self.laura, 'Nuevo cliente asignado', 'Floristería Jazmín', 'ASIGNACION', ('CLIENTE', c['floristeria'].pk), 26, 'LEIDA'),
            (self.laura, 'Ha vencido la factura ' + (f_panaderia.numero_completo if f_panaderia else ''), 'Panadería Lucía S.L.', 'VENCIMIENTO',
             ('FACTURA', f_panaderia.pk) if f_panaderia else None, 30, 'ATENDIDA'),
            (self.laura, 'Copia de seguridad completada', 'Sistema', 'SISTEMA', ('PROCESO', 1), 30, 'LEIDA'),
            (self.carlos, 'Ana López te ha mencionado', 'El cliente no reconoce el cargo de noviembre', 'MENCION', None, 50, 'NO_LEIDA'),
            (self.carlos, 'No se pudo enviar una factura a Talleres Norte S.A.', 'Revisa el email de contacto', 'ENVIO', ('CLIENTE', c['talleres'].pk), 2, 'NO_LEIDA'),
            (self.sara, 'Nueva solicitud: Factura de importe alto para Construcciones Atlas S.A.', 'Ana López', 'APROBACION', None, 4, 'NO_LEIDA'),
            (self.jorge, 'Rechazada tu solicitud de vencimiento especial', 'Preferimos mantener el día 5', 'APROBACION', None, 20, 'LEIDA'),
        ]
        for u, msg, det, cat, el, horas, estado in datos:
            tipo, ident = el if el else ('', None)
            if tipo == 'PROCESO':
                from configuracion.models import EjecucionProceso
                e = EjecucionProceso.objects.first()
                ident = e.pk if e else None
                tipo = 'PROCESO' if e else ''
            Notificacion.objects.create(usuario=u, mensaje=msg, detalle=det, categoria=cat, tipo_elemento=tipo, id_elemento=ident,
                                        estado=estado, prioridad='ALTA' if cat in ('ENVIO', 'VENCIMIENTO') else 'MEDIA',
                                        fecha_creacion=ahora - timedelta(hours=horas))
