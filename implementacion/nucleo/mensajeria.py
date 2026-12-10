"""
Patrón Adapter (Bloque 1, IMensajeria): el negocio envía mensajes a través de esta interfaz
y no sabe qué proveedor hay detrás. Los proveedores son simulados (FR35, NFR6): sustituirlos
por unos reales solo exige escribir otro adaptador.

- EmailAdapter: usa el backend de correo de Django (en desarrollo, ficheros en var/correos).
  Simula un rebote si el dominio del destinatario está en settings.DOMINIOS_REBOTE.
- WhatsAppAdapter: guarda cada mensaje en var/whatsapp/ y falla si el número no es válido.
"""
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils import timezone

from .validadores import email_valido, telefono_valido


@dataclass
class ResultadoEnvio:
    """Lo que devuelve enviar(): se evalúa como bool (¿lo aceptó el proveedor?) y además guarda el
    detalle del error o del rebote para el historial de envíos (CU-10)."""
    exitoso: bool
    detalle: str = ''

    def __bool__(self):
        return self.exitoso


@dataclass
class Adjunto:
    nombre: str
    contenido: bytes
    tipo: str = 'application/pdf'


class IMensajeria(ABC):
    canal = ''

    @abstractmethod
    def enviar(self, destinatario, asunto, cuerpo, adjuntos=None) -> ResultadoEnvio:
        """Envía un mensaje y devuelve si el proveedor lo aceptó."""


class EmailAdapter(IMensajeria):
    canal = 'EMAIL'

    def enviar(self, destinatario, asunto, cuerpo, adjuntos=None):
        if not email_valido(destinatario):
            return ResultadoEnvio(False, f'Dirección de email no válida: {destinatario}')
        dominio = destinatario.rsplit('@', 1)[-1].lower()
        if dominio in settings.DOMINIOS_REBOTE:
            return ResultadoEnvio(False, f'El servidor de {dominio} ha rechazado el mensaje (rebote).')
        mensaje = EmailMessage(asunto or '(sin asunto)', cuerpo, settings.DEFAULT_FROM_EMAIL, [destinatario])
        for a in adjuntos or []:
            mensaje.attach(a.nombre, a.contenido, a.tipo)
        try:
            mensaje.send(fail_silently=False)
        except Exception as e:  # noqa: BLE001 - el fallo se registra en ENVIO
            return ResultadoEnvio(False, f'Error del proveedor de email: {e}')
        return ResultadoEnvio(True, 'Aceptado por el proveedor de email')


class WhatsAppAdapter(IMensajeria):
    canal = 'WHATSAPP'

    def enviar(self, destinatario, asunto, cuerpo, adjuntos=None):
        if not telefono_valido(destinatario):
            return ResultadoEnvio(False, f'Número no apto para WhatsApp: {destinatario}')
        carpeta = settings.VAR_DIR / 'whatsapp'
        carpeta.mkdir(parents=True, exist_ok=True)
        instante = timezone.now()
        registro = {'para': destinatario, 'mensaje': cuerpo, 'adjuntos': [a.nombre for a in adjuntos or []],
                    'fecha': instante.isoformat()}
        nombre = f'{instante:%Y%m%d-%H%M%S-%f}.json'
        (carpeta / nombre).write_text(json.dumps(registro, ensure_ascii=False, indent=1), encoding='utf-8')
        return ResultadoEnvio(True, 'Aceptado por el proveedor de WhatsApp (simulado)')


_ADAPTADORES = {'EMAIL': EmailAdapter, 'WHATSAPP': WhatsAppAdapter}


def obtener_mensajeria(canal) -> IMensajeria:
    """Adaptador por defecto de cada canal. Quien envía puede recibir otro IMensajeria por parámetro."""
    return _ADAPTADORES[canal]()
