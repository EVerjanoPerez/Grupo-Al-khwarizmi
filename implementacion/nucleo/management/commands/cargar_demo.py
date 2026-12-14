"""
Carga datos ficticios de demostración (FR62, NFR18). Los clientes, sus NIF y sus emails son inventados; las cuentas de usuario llevan los nombres del equipo.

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
            f'Demo cargada. Entra con francisco.delatorre@turbineh.com (administrador), esperanza.verjano@turbineh.com '
            f'(superadministradora) o juancarlos.aguilera@turbineh.com (usuario). Contraseña: {CLAVE_DEMO}'))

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
        for nombre, precio, iva in [('Puesta en marcha de Brain OS', 850, 21), ('Revisión trimestral de flujos', 120, 21),
                                    ('Auditoría de procesos', 320, 21), ('Usuario adicional (mes)', 45, 21), ('Visita presencial', 29, 21),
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
        self.esperanza = U.create_user('esperanza.verjano@turbineh.com', 'Esperanza Verjano', CLAVE_DEMO, rol='SUPERADMIN', puede_gestionar_usuarios=True, fecha_alta=hace)
        self.francisco = U.create_user('francisco.delatorre@turbineh.com', 'Francisco de la Torre', CLAVE_DEMO, rol='ADMIN', puede_gestionar_usuarios=True,
                                       fecha_alta=hace, telefono='+34611480273')
        self.alvaro = U.create_user('alvaro.nieto@turbineh.com', 'Álvaro Nieto', CLAVE_DEMO, rol='ADMIN', fecha_alta=hace)
        self.juancarlos = U.create_user('juancarlos.aguilera@turbineh.com', 'Juan Carlos Aguilera', CLAVE_DEMO, rol='USUARIO', fecha_alta=hace)
        self.marcondes = U.create_user('marcondes.sanchez@turbineh.com', 'Marcondes Sánchez', CLAVE_DEMO, rol='USUARIO', fecha_alta=hace)
        U.create_user('itziar.olabarria@turbineh.com', 'Itziar Olabarria', None, rol='USUARIO', invitacion_pendiente=True,
                      fecha_invitacion=timezone.now() - timedelta(days=4))
        U.create_user('teodoro.quiles@turbineh.com', 'Teodoro Quiles', CLAVE_DEMO, rol='USUARIO', activo=False, motivo_desactivacion='Ha dejado la empresa',
                      fecha_alta=hace)
        for u, dias in ((self.francisco, 0), (self.esperanza, 1), (self.alvaro, 0), (self.juancarlos, 0), (self.marcondes, 6)):
            u.last_login = timezone.now() - timedelta(days=dias, hours=1)
            u.save(update_fields=['last_login'])

    # ------------------------------------------------------------------ clientes
    def clientes(self):
        from clientes.models import Cliente, ClienteEtiqueta, ContactoCliente
        hoy = timezone.localdate()
        datos = [
            # clave, nombre comercial, razón social, letra, nº, dirección, cp, ciudad, sector, rango, responsable, contacto, email, teléfono, wa, etiquetas, idioma, país, moneda
            ('obrador', 'Obrador Ugarte S.L.', 'Obrador Ugarte S.L.', 'B', 4071839, 'C/ Dato 18', '01005', 'Vitoria-Gasteiz', 'Alimentación', 'B', 'francisco',
             'Edurne Arana', 'facturas@obradorugarte.es', '+34645218903', True, 'Multisede, Campaña de Navidad', 'es', 'ES', 'EUR'),
            ('forjas', 'Forjas Arrieta S.A.', 'Forjas Arrieta S.A.', 'A', 2093561, 'Polígono de Maqua, nave 7', '33403', 'Avilés', 'Industria', 'C', 'juancarlos',
             'Covadonga Prieto', 'facturas@rebote.test', '+34684390217', False, 'Exige pedido de compra', 'es', 'ES', 'EUR'),
            ('clinica', 'Clínica Dental Albéniz', 'Clínica Dental Albéniz S.L.', 'B', 9612047, 'C/ Literato Azorín 9', '46006', 'Valencia', 'Salud', 'D', 'francisco',
             'Remedios Cuesta', 'recepcion@clinicaalbeniz.es', '+34651804236', False, 'Vino por recomendación', 'es', 'ES', 'EUR'),
            ('asesoria', 'Asesoría Brocal S.L.', 'Asesoría Brocal S.L.', 'B', 7340582, 'C/ Claudio Marcelo 11', '14002', 'Córdoba', 'Servicios', 'B', 'marcondes',
             'Fuensanta Leiva', 'administracion@asesoriabrocal.es', '+34657129384', True, '', 'es', 'ES', 'EUR'),
            ('hotel', 'Hotel Calablanca S.L.', 'Hotel Calablanca S.L.', 'B', 2918764, 'Paseo de Burriana 30', '29780', 'Nerja', 'Hostelería', 'C', 'juancarlos',
             'Salvador Ortuño', 'contabilidad@hotelcalablanca.es', '+34622873051', False, 'Estacional', 'es', 'ES', 'EUR'),
            ('academia', 'Academia Tangente', 'Tangente Formación S.L.', 'B', 8405139, 'C/ Pedro Antonio de Alarcón 41', '18004', 'Granada', 'Educación', 'A', 'marcondes',
             'Daniel Ferrándiz', 'secretaria@academiatangente.es', '+34619402785', False, 'Piloto Brain OS', 'es', 'ES', 'EUR'),
            ('viveros', 'Viveros El Tejar', 'Viveros El Tejar S.L.', 'B', 5527410, 'Ctra. de Toledo km 2', '28300', 'Aranjuez', 'Comercio', 'A', None,
             'Amparo Lucena', 'amparo@viveroseltejar.es', '+34675310942', True, '', 'es', 'ES', 'EUR'),
            ('ebrosa', 'Construcciones Ebrosa S.A.', 'Construcciones Ebrosa S.A.', 'A', 5014283, 'Av. de Cataluña 245', '50014', 'Zaragoza', 'Construcción', 'D', 'francisco',
             'Joaquín Lasheras', 'pagos@ebrosa.es', '+34696052718', False, 'Exige pedido de compra', 'es', 'ES', 'EUR'),
            ('optica', 'Óptica Alhama', 'Óptica Alhama S.L.', 'B', 3086651, 'C/ Trapería 17', '30001', 'Murcia', 'Comercio', 'A', 'alvaro',
             'Pilar Sandoval', 'pilar@opticaalhama.es', '+34638215407', False, '', 'es', 'ES', 'EUR'),
            ('bar', 'Bar La Caleta', 'Hostelería La Caleta S.L.', 'B', 1179204, 'C/ Virgen de la Palma 3', '11002', 'Cádiz', 'Hostelería', 'A', 'alvaro',
             'Andrés Galindo', 'barlacaleta@correo.es', '', False, '', 'es', 'ES', 'EUR'),
            ('papeleria', 'Papelería Lagasca', 'Papelería Lagasca S.L.', 'B', 6852093, 'C/ Lagasca 58', '28001', 'Madrid', 'Comercio', 'A', 'francisco',
             'Tomás Herráiz', 'papelerialagasca@correo.es', '', False, '', 'es', 'ES', 'EUR'),
            ('estudio', 'Ugarte y Lasa Arquitectos', 'Ugarte y Lasa Arquitectos S.L.P.', 'B', 6643207, 'C/ Còrsega 312', '', 'Barcelona', 'Servicios', 'A', 'juancarlos',
             'Nerea Lasa', 'estudio@ugartelasa.com', '+34677905128', False, 'Piloto Brain OS', 'es', 'ES', 'EUR'),
            ('transportes', 'Transportes Sastre', 'Transportes Sastre S.L.', 'B', 4739016, 'Ctra. de Soria km 4', '47012', 'Valladolid', 'Transporte', 'C', 'alvaro',
             'Olga Pastrana', 'facturas@transportessastre.es', '+34663471820', True, '', 'es', 'ES', 'EUR'),
            ('harrowgate', 'Harrowgate Data', 'Harrowgate Data Ltd', 'GB', 0, '14 Clerkenwell Road', 'EC1M 5PA', 'London', 'Tecnología', 'B', 'alvaro',
             'Imogen Pritchard', 'accounts@harrowgatedata.co.uk', '+447700900481', False, 'Acuerdo de reventa', 'en', 'GB', 'GBP'),
        ]
        usuarios = {'francisco': self.francisco, 'juancarlos': self.juancarlos, 'marcondes': self.marcondes, 'alvaro': self.alvaro, None: None}
        self.c = {}
        for (clave, nc, rs, letra, num, dire, cp, ciudad, sector, rango, resp, contacto, email, tel, wa, etq, idioma, pais, moneda) in datos:
            nif = 'GB284716093' if letra == 'GB' else cif(letra, num)
            c = Cliente.objects.create(nombre_comercial=nc, razon_social=rs, nif=nif, direccion_fiscal=dire, codigo_postal=cp, ciudad=ciudad,
                                       pais=pais, moneda=moneda, idioma=idioma, sector=sector, tarifa_rango=self.tarifas[rango],
                                       responsable=usuarios[resp], creado_por=self.francisco,
                                       fecha_alta=instante(hoy - timedelta(days=random.randint(300, 640)), 11))
            ContactoCliente.objects.create(cliente=c, nombre=contacto, email=email, telefono=tel, funcion='FACTURACION', idioma=idioma,
                                           consiente_whatsapp=wa, cargo='Gerente' if clave in ('obrador', 'asesoria') else 'Administración')
            for e in [x.strip() for x in etq.split(',') if x.strip()]:
                ClienteEtiqueta.objects.create(cliente=c, etiqueta=e)
            self.c[clave] = c
        ContactoCliente.objects.create(cliente=self.c['obrador'], nombre='Koldo Ugarte', email='koldo@obradorugarte.es', telefono='+34688530174',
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
            if clave in ('viveros',):
                continue
            subs[clave] = Suscripcion.objects.create(cliente=c, plan='Brain OS', cuota_mensual=c.tarifa_rango.cuota_mensual,
                                                     dia_vencimiento=20 if clave == 'optica' else 5,
                                                     fecha_inicio=inicio.replace(day=1), estado='ACTIVA', prorrata_emitida=True)
        self.subs = subs
        pagar_no = {('obrador', -1), ('obrador', 0), ('bar', -2), ('bar', -1), ('bar', 0), ('estudio', 0), ('asesoria', 0),
                    ('ebrosa', 0), ('hotel', 0), ('harrowgate', 0), ('transportes', 0), ('optica', 0)}
        recurrentes = {}
        for i, mes in enumerate(meses):
            rel = i - (len(meses) - 1)
            if rel == -1:   # Academia Tangente pausa desde el mes pasado
                s = subs['academia']
                s.estado, s.fecha_inicio_pausa = 'PAUSADA', mes
                s.fecha_reactivacion_prevista = hoy + timedelta(days=3)
                s.motivo_pausa = 'Cierre temporal del local por reforma'
                s.save()
            if mes == meses[2]:   # Ugarte y Lasa Arquitectos se da de alta más tarde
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
                self._puntual('hotel', mes.replace(day=14), [('Auditoría de procesos', 1, 320, 0), ('Visita presencial', 1, 29, 0)], pagar=True)
            if rel == -1:
                self.ebrosa_puntual = self._puntual('ebrosa', mes.replace(day=17), [('Puesta en marcha de Brain OS', 1, 850, 0),
                                                                                    ('Revisión trimestral de flujos', 1, 120, 0), ('Visita presencial', 1, 55, 0)])
                self.hotel_disputa = self._puntual('hotel', mes.replace(day=20), [('Formación (hora)', 5, 60, 0), ('Consultoría (hora)', 1, 112.5, 0)])
            if rel == -6:   # Papelería Lagasca se da de baja
                pass
            if rel == -4:
                s = subs['papeleria']
                s.fecha_fin, s.estado, s.motivo_baja = ultimo_dia(mes), 'CANCELADA', 'Cierre del negocio'
                s.save()
                k = self.c['papeleria']
                k.estado, k.fecha_baja, k.motivo_baja = 'BAJA', ultimo_dia(mes), 'Cierre del negocio'
                k.save()
        self.estudio_falta_cp()
        # Pagos y envíos con sus fechas
        for (cliente_id, rel), f in sorted(recurrentes.items(), key=lambda x: x[1].numero):
            clave = next(k for k, c in self.c.items() if c.pk == cliente_id)
            Envio.objects.create(factura=f, tipo='FACTURA', canal='EMAIL', destinatario=f.cliente.contacto_principal.email,
                                 fecha_envio=instante(f.fecha_emision, 9, 5), exitoso=clave != 'forjas' or rel < 0,
                                 estado='ENVIADO' if clave != 'forjas' or rel < 0 else 'FALLIDO',
                                 detalle_error='' if clave != 'forjas' or rel < 0 else 'El servidor de rebote.test ha rechazado el mensaje (rebote).')
            if (clave, rel) in pagar_no or clave == 'academia' and rel >= -1:
                continue
            if rel == 0 and clave in ('clinica',):
                continue
            dia = f.fecha_emision + timedelta(days=random.randint(1, 6))
            if dia > hoy:
                continue
            self._cobro(f, dia, 'STRIPE' if clave != 'transportes' else 'REVOLUT')
        marcar_vencidas(hoy)
        # Recordatorios enviados a la factura vencida de Obrador Ugarte
        vencida = recurrentes.get((self.c['obrador'].pk, -1))
        if vencida:
            for d, et in [(vencida.fecha_vencimiento - timedelta(days=2), 'Amistoso · día 3'), (vencida.fecha_vencimiento, 'Al vencimiento'),
                          (vencida.fecha_vencimiento + timedelta(days=3), 'Tras el vencimiento')]:
                if d <= hoy:
                    Envio.objects.create(factura=vencida, tipo='RECORDATORIO', canal='EMAIL', destinatario='facturas@obradorugarte.es',
                                         fecha_envio=instante(d), exitoso=True, estado='ENVIADO', etiqueta=et)
        self.recurrentes = recurrentes
        asegurar_periodos(10)
        for p in PeriodoContable.objects.filter(fecha_fin__lt=sumar_meses(actual, -1)):
            p.cerrado, p.fecha_cierre, p.cerrado_por = True, instante(p.fecha_fin + timedelta(days=5), 10), self.francisco
            p.save()
        Cobro  # noqa: B018

    def estudio_falta_cp(self):
        """Ugarte y Lasa Arquitectos se queda sin código postal para mostrar el error guiado al emitir."""
        c = self.c['estudio']
        c.codigo_postal = ''
        c.save()

    def _puntual(self, clave, fecha, lineas, pagar=False):
        from facturacion.servicios import crear_borrador, emitir
        c = self.c[clave]
        if not c.codigo_postal:
            c.codigo_postal = '08036'
            c.save()
        f = crear_borrador(c, self.francisco if c.responsable is None else c.responsable,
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
        from facturacion.models import Factura, SolicitudAprobacion
        from facturacion.servicios import (crear_borrador, crear_presupuesto, crear_rectificativa, emitir, enviar_factura,
                                           fijar_importe_rectificativa, responder_presupuesto, solicitar_cierre_deuda)
        from usuarios.models import AlertaCorporativa, Comentario, DocumentoAdjunto
        from nucleo.fechas import primer_dia, sumar_meses
        hoy = timezone.localdate()
        c = self.c
        # Envío real de la factura de este mes de Forjas Arrieta: rebota y abre una incidencia de entrega
        f_forjas = self.recurrentes.get((c['forjas'].pk, 0))
        if f_forjas:
            enviar_factura(f_forjas, None, reintento=True)
        # Disputa de Hotel Calablanca
        inc = abrir_incidencia(self.juancarlos, 'El cliente no reconoce el cargo de noviembre',
                               'El cliente dice que la formación de noviembre no se impartió completa y pide el detalle del servicio.',
                               self.juancarlos, 'ALTA', factura=self.hotel_disputa, es_disputa=True, fecha_revision=hoy + timedelta(days=6))
        for autor, texto, dias in [(self.juancarlos, 'He llamado al cliente: dice que el servicio no se prestó completo.', 6),
                                   (self.marcondes, 'Adjunto el parte de trabajo firmado. @Juan Carlos Aguilera ¿se lo reenvías?', 5),
                                   (self.juancarlos, 'Reenviado. Esperamos respuesta antes de la fecha de revisión.', 3)]:
            Comentario.objects.create(autor=autor, incidencia=inc, texto=texto, fecha_creacion=timezone.now() - timedelta(days=dias))
        DocumentoAdjunto.objects.create(usuario=self.marcondes, incidencia=inc, nombre_archivo='parte_trabajo_firmado.pdf', formato='PDF',
                                        tipo='DOCUMENTO_FIRMADO', tamano_bytes=245000,
                                        archivo=ContentFile(self._pdf_simple('Parte de trabajo firmado'), name='parte_trabajo_firmado.pdf'))
        abrir_incidencia(self.marcondes, 'Datos fiscales incorrectos en una factura', 'El cliente indica que la dirección fiscal ha cambiado.',
                         self.marcondes, 'MEDIA', cliente=c['forjas'])
        abrir_incidencia(self.francisco, 'Pide cambiar el día de vencimiento', 'Quiere pagar el día 15 porque cobra a mitad de mes.',
                         self.francisco, 'MEDIA', cliente=c['academia'])
        abrir_incidencia(self.alvaro, 'Duda sobre el IVA aplicado', 'Pregunta si le corresponde el IVA reducido.', self.alvaro, 'BAJA', cliente=c['optica'])
        # Comentarios en la ficha de Obrador Ugarte
        for autor, texto, dias, restr in [(self.juancarlos, 'Ojo con los descuentos, ya tuvo uno en 2025.', 36, True),
                                          (self.francisco, 'Prefiere que le llamemos por la mañana.', 27, False),
                                          (self.marcondes, '@Francisco de la Torre pagará la de noviembre por transferencia la semana que viene.', 2, False)]:
            Comentario.objects.create(autor=autor, cliente=c['obrador'], texto=texto, restringido_solo_admin=restr,
                                      fecha_creacion=timezone.now() - timedelta(days=dias))
        DocumentoAdjunto.objects.create(usuario=self.francisco, cliente=c['obrador'], nombre_archivo='contrato_firmado.pdf', formato='PDF',
                                        tipo='DOCUMENTO_FIRMADO', tamano_bytes=1200000,
                                        archivo=ContentFile(self._pdf_simple('Contrato firmado'), name='contrato_firmado.pdf'))
        # Facturas puntuales de este mes
        asesoria1 = crear_borrador(c['asesoria'], self.marcondes, [{'concepto': 'Consultoría (hora)', 'cantidad': D(1), 'precio_unitario': D('73.55'),
                                                                    'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                                   fecha=hoy - timedelta(days=4), fecha_vencimiento=hoy + timedelta(days=1))
        emitir(asesoria1, self.marcondes, enviar=False, fecha=hoy - timedelta(days=4))
        asesoria2 = crear_borrador(c['asesoria'], self.marcondes, [{'concepto': 'Visita presencial', 'cantidad': D(1), 'precio_unitario': D('46.45'),
                                                                    'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                                   fecha=hoy - timedelta(days=4), fecha_vencimiento=hoy + timedelta(days=1))
        emitir(asesoria2, self.marcondes, enviar=False, fecha=hoy - timedelta(days=4))
        crear_borrador(c['clinica'], self.francisco, [{'concepto': 'Auditoría de procesos', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                      {'concepto': 'Usuario adicional (mes)', 'cantidad': D(4), 'precio_unitario': D(45), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                       notas='Pendiente de confirmar con la clínica cuántos usuarios necesita.')
        crear_borrador(c['estudio'], self.juancarlos, [{'concepto': 'Formación (hora)', 'cantidad': D(3), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        # Factura de importe alto esperando a la superadministradora
        alta = crear_borrador(c['ebrosa'], self.marcondes, [{'concepto': 'Integración a medida', 'cantidad': D(5), 'precio_unitario': D(1200), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                     {'concepto': 'Formación (hora)', 'cantidad': D(16), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        from facturacion.servicios import solicitar_emision
        solicitar_emision(alta, self.marcondes)
        # Rectificativa ya emitida (Hotel Calablanca) y otra pendiente (Forjas Arrieta)
        pagada_hotel = Factura.objects.filter(cliente=c['hotel'], tipo='RECURRENTE', estado='PAGADA').order_by('fecha').first()
        rect = pagada_hotel.crear_rectificativa('Se aplicó mal el descuento pactado del primer trimestre.', self.marcondes)
        fijar_importe_rectificativa(rect, pagada_hotel.importe_total - 45)
        s = crear_solicitud('RECTIFICATIVA', self.marcondes, rect.motivo, cliente=c['hotel'], factura=rect, importe=rect.importe_total,
                            valor_texto='−45,00 €', datos={'original': pagada_hotel.numero_completo})
        rect.cambiar_estado('PENDIENTE_APROBACION', self.marcondes)
        resolver(s, self.francisco, True, 'Correcto, revisado con el contrato.')
        pagada_forjas = Factura.objects.filter(cliente=c['forjas'], tipo='RECURRENTE', estado='PAGADA').order_by('-fecha').first()
        crear_rectificativa(pagada_forjas, self.juancarlos, pagada_forjas.importe_total - 23, 'Cuota', 'Se aplicó la tarifa del rango C cuando le correspondía la del B.')
        # Incobrable pendiente (Bar La Caleta)
        vencida_bar = Factura.objects.filter(cliente=c['bar'], estado='VENCIDA').order_by('fecha').first()
        if vencida_bar:
            solicitar_cierre_deuda(vencida_bar, self.alvaro, 'INCOBRABLE', 'El local lleva cerrado dos meses y no responde a ningún contacto.')
        # Excepciones comerciales: una aprobada (Academia Tangente) y un descuento pendiente (Clínica Dental Albéniz)
        exc = solicitar_excepcion(self.subs['academia'], self.marcondes, 'MES_GRATIS', None, sumar_meses(primer_dia(hoy), 2) - timedelta(days=1),
                                  'Compensación por la incidencia del verano.', desde=sumar_meses(primer_dia(hoy), 1))
        resolver(exc.solicitud, self.francisco, True, 'De acuerdo.')
        solicitar_excepcion(self.subs['clinica'], self.juancarlos, 'DESCUENTO', D(20), sumar_meses(primer_dia(hoy), 4) - timedelta(days=1),
                            'Ha abierto una segunda consulta y se ha negociado un descuento durante el primer trimestre para que siga con nosotros.')
        # Vencimiento especial (Óptica Alhama)
        crear_solicitud('VENCIMIENTO_ESPECIAL', self.alvaro, 'Cobra a final de mes: pide pagar el día 20.', cliente=c['optica'],
                        suscripcion=self.subs['optica'], valor_texto='20', datos={'dia': 20})
        # Revisiones de rango: la mayoría hechas este año; Asesoría Brocal pendiente de aprobar
        for clave in ('obrador', 'clinica', 'ebrosa', 'transportes', 'harrowgate', 'bar'):
            RevisionRango.objects.create(cliente=c[clave], tarifa_rango_anterior=c[clave].tarifa_rango, tarifa_rango_nueva=c[clave].tarifa_rango,
                                         facturacion_anual=c[clave].tarifa_rango.facturacion_minima + 10000, fuente_dato='Cuentas anuales',
                                         fecha_revision=hoy - timedelta(days=random.randint(5, 40)), fecha_efecto=sumar_meses(primer_dia(hoy), 1),
                                         cuota_anterior=c[clave].tarifa_rango.cuota_mensual, cuota_nueva=c[clave].tarifa_rango.cuota_mensual,
                                         aplicada=True, creada_por=self.francisco)
        registrar_revision(c['asesoria'], self.francisco, D(134500), 'Cuentas anuales', hoy - timedelta(days=30), sumar_meses(primer_dia(hoy), 1))
        # Solicitudes ya resueltas
        s = crear_solicitud('DESCUENTO_FACTURA', self.juancarlos, 'Descuento por volumen en una factura puntual.', cliente=c['hotel'],
                            importe=D('2400'), valor_texto='2.400,00 €')
        resolver(s, self.francisco, True, 'Aprobado.')
        s = crear_solicitud('VENCIMIENTO_ESPECIAL', self.francisco, 'Quiere pagar el día 25.', cliente=c['forjas'], suscripcion=self.subs['forjas'],
                            valor_texto='25', datos={'dia': 5})
        resolver(s, self.alvaro, False, 'Preferimos mantener el día 5: ya tiene pagos atrasados.')
        # Presupuestos
        p1 = crear_presupuesto(c['obrador'], self.marcondes, [{'concepto': 'Puesta en marcha de Brain OS', 'cantidad': D(1), 'precio_unitario': D(850), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                              {'concepto': 'Revisión trimestral de flujos', 'cantidad': D(2), 'precio_unitario': D(120), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=19), 'Plazo de ejecución: 2 semanas desde la aceptación.')
        p1.estado, p1.fecha_envio = 'ENVIADO', hoy - timedelta(days=11)
        p1.save()
        p2 = crear_presupuesto(c['hotel'], self.juancarlos, [{'concepto': 'Integración a medida', 'cantidad': D(2), 'precio_unitario': D(1200), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=22))
        p2.estado, p2.fecha_envio = 'ENVIADO', hoy - timedelta(days=8)
        p2.save()
        responder_presupuesto(p2, self.juancarlos, True, ContentFile(self._pdf_simple('Aceptación del presupuesto'), name='aceptacion_email.pdf'))
        p3 = crear_presupuesto(c['forjas'], self.juancarlos, [{'concepto': 'Auditoría de procesos', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=20))
        p3.estado, p3.fecha_envio = 'ENVIADO', hoy - timedelta(days=10)
        p3.save()
        responder_presupuesto(p3, self.juancarlos, False, ContentFile(self._pdf_simple('Rechazo del presupuesto'), name='rechazo_email.pdf'))
        p4 = crear_presupuesto(c['clinica'], self.francisco, [{'concepto': 'Auditoría de procesos', 'cantidad': D(1), 'precio_unitario': D(320), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                              {'concepto': 'Usuario adicional (mes)', 'cantidad': D(4), 'precio_unitario': D(45), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)},
                                                              {'concepto': 'Visita presencial', 'cantidad': D(1), 'precio_unitario': D(29), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}],
                               hoy + timedelta(days=30))
        p4.estado, p4.fecha_envio = 'ENVIADO', hoy - timedelta(days=2)
        p4.save()
        crear_presupuesto(c['academia'], self.marcondes, [{'concepto': 'Formación (hora)', 'cantidad': D(4), 'precio_unitario': D(60), 'porcentaje_descuento': D(0), 'porcentaje_impuesto': D(21)}])
        # Cobros que llegan por la pasarela y no se pueden conciliar solos
        stripe, revolut = obtener_pasarela('STRIPE'), obtener_pasarela('REVOLUT')
        for cobro in [stripe.nuevo_cobro('pi_3QX9aKdemo01', D('145.20'), hoy - timedelta(days=1), 'EUR', 'Pago facturas', 'Asesoria Brocal SL'),
                      revolut.nuevo_cobro('TRF-88213', D('300.00'), hoy - timedelta(days=2), 'EUR', 'Transferencia', 'R. Albarracín'),
                      stripe.nuevo_cobro('pi_3QW1bTdemo02', D('59.00'), hoy - timedelta(days=2), 'EUR', 'Pago cuota', '')]:
            registrar_movimiento(cobro)
        # Delegación temporal: Marcondes Sánchez está de vacaciones
        crear_delegacion(self.marcondes, self.francisco, hoy - timedelta(days=8), hoy + timedelta(days=3),
                         list(c_ for c_ in self.c.values() if c_.responsable == self.marcondes), self.francisco)
        # Alertas corporativas
        for nombre, cond, valor, dest, canales, activa in [
                ('Factura vencida más de 30 días', 'FACTURA_VENCIDA_DIAS', 30, [self.francisco, self.alvaro], ['INTERNO', 'EMAIL'], True),
                ('Cobro sin conciliar más de 2 días', 'COBRO_SIN_CONCILIAR_DIAS', 2, [self.francisco], ['INTERNO'], True),
                ('Error en un proceso automático', 'PROCESO_FALLIDO', 0, [self.esperanza], ['INTERNO', 'EMAIL', 'WHATSAPP'], True),
                ('Cliente con más de 500 € pendientes', 'DEUDA_CLIENTE_SUPERIOR', 500, [self.francisco, self.alvaro], ['INTERNO'], True),
                ('Tres fallos de envío', 'FALLOS_ENVIO', 3, [self.francisco], ['INTERNO'], False)]:
            a = AlertaCorporativa.objects.create(nombre=nombre, condicion=cond, valor_umbral=valor, canales=canales, activa=activa, creada_por=self.esperanza)
            a.destinatarios.set(dest)
        auditar(self.esperanza, 'Configuración', 'Umbrales · Necesita administrador desde', '800.00', '1000.00')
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
        f_obrador = self.recurrentes.get((c['obrador'].pk, -1))
        f_forjas = self.recurrentes.get((c['forjas'].pk, 0))
        from facturacion.models import SolicitudAprobacion
        exc = SolicitudAprobacion.objects.filter(tipo='EXCEPCION_COMERCIAL', estado='APROBADA').first()
        datos = [
            (self.francisco, 'Marcondes Sánchez te ha mencionado', 'Obrador Ugarte S.L.', 'MENCION', ('CLIENTE', c['obrador'].pk), 12 / 60, 'NO_LEIDA'),
            (self.francisco, f'Forjas Arrieta ha pagado', 'Stripe', 'PAGO', ('FACTURA', f_forjas.pk) if f_forjas else ('CLIENTE', c['forjas'].pk), 1, 'NO_LEIDA'),
            (self.francisco, 'Nueva solicitud: Descuento del 20 % para Clínica Dental Albéniz', 'Juan Carlos Aguilera · −20 %', 'APROBACION', None, 3, 'NO_LEIDA'),
            (self.francisco, 'Aprobada la excepción de Academia Tangente', 'Mes gratis', 'APROBACION', ('SOLICITUD_APROBACION', exc.pk) if exc else None, 5, 'LEIDA'),
            (self.francisco, 'Nuevo cliente asignado', 'Viveros El Tejar', 'ASIGNACION', ('CLIENTE', c['viveros'].pk), 26, 'LEIDA'),
            (self.francisco, 'Ha vencido la factura ' + (f_obrador.numero_completo if f_obrador else ''), 'Obrador Ugarte S.L.', 'VENCIMIENTO',
             ('FACTURA', f_obrador.pk) if f_obrador else None, 30, 'ATENDIDA'),
            (self.francisco, 'Copia de seguridad completada', 'Sistema', 'SISTEMA', ('PROCESO', 1), 30, 'LEIDA'),
            (self.juancarlos, 'Marcondes Sánchez te ha mencionado', 'El cliente no reconoce el cargo de noviembre', 'MENCION', None, 50, 'NO_LEIDA'),
            (self.juancarlos, 'No se pudo enviar una factura a Forjas Arrieta S.A.', 'Revisa el email de contacto', 'ENVIO', ('CLIENTE', c['forjas'].pk), 2, 'NO_LEIDA'),
            (self.esperanza, 'Nueva solicitud: Factura de importe alto para Construcciones Ebrosa S.A.', 'Marcondes Sánchez', 'APROBACION', None, 4, 'NO_LEIDA'),
            (self.alvaro, 'Rechazada tu solicitud de vencimiento especial', 'Preferimos mantener el día 5', 'APROBACION', None, 20, 'LEIDA'),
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
