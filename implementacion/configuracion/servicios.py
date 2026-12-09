"""Servicios transversales de configuración: auditoría, periodos y plantillas de mensajes."""
import re
from contextlib import contextmanager

from django.utils import timezone

from .models import ConfiguracionSistema, EjecucionProceso, PeriodoContable, PlantillaMensaje, RegistroAuditoria


class PeriodoCerrado(Exception):
    pass


def config():
    return ConfiguracionSistema.obtener_instancia()


def auditar(usuario, operacion, entidad, antes='', despues=''):
    """Deja constancia en la auditoría de negocio (FR59). Nunca se edita ni se borra."""
    return RegistroAuditoria.objects.create(
        usuario=usuario if (usuario and usuario.is_authenticated) else None,
        tipo_operacion=operacion[:60], entidad_afectada=str(entidad)[:160],
        valor_anterior=str(antes or ''), valor_nuevo=str(despues or ''))


def comprobar_periodo_abierto(fecha, accion='hacer cambios'):
    """En un periodo cerrado no se permiten cambios ordinarios en elementos económicos (FR31)."""
    if fecha and PeriodoContable.fecha_cerrada(fecha):
        raise PeriodoCerrado(f'No se puede {accion}: el periodo de {fecha:%m/%Y} está cerrado. '
                             'Un superadministrador puede reabrirlo indicando el motivo.')


@contextmanager
def registrar_proceso(tipo, clave='', usuario=None):
    """Registra cada ejecución de un proceso automático con sus totales (FR56). Si algo falla,
    la ejecución queda como FALLIDA con el motivo: nada falla en silencio (NFR10)."""
    ejecucion = EjecucionProceso.objects.create(tipo_proceso=tipo, clave=clave, lanzado_por=usuario)
    try:
        yield ejecucion
    except Exception as e:
        ejecucion.estado = EjecucionProceso.Estado.FALLIDA
        ejecucion.fecha_fin = timezone.now()
        ejecucion.detalle_errores = (ejecucion.detalle_errores + f'\n{type(e).__name__}: {e}').strip()
        ejecucion.save()
        from usuarios.servicios import notificar_superadmins
        notificar_superadmins(f'Ha fallado el proceso «{ejecucion.get_tipo_proceso_display()}»', detalle=str(e)[:200],
                              prioridad='ALTA', elemento=('PROCESO', ejecucion.pk))
        raise
    else:
        if ejecucion.estado == EjecucionProceso.Estado.PROCESANDO:
            ejecucion.terminar(ejecucion.resumen)


# ------------------------------------------------------------------ plantillas (FR36)

VARIABLES = {
    'empresa': 'Nombre del cliente', 'contacto': 'Nombre del contacto', 'numero': 'Número de factura',
    'importe': 'Importe total', 'vencimiento': 'Fecha de vencimiento', 'responsable': 'Responsable interno',
    'soporte': 'Email de soporte', 'telefono_soporte': 'Teléfono de soporte', 'enlace': 'Enlace',
    'nombre': 'Nombre del usuario', 'validez': 'Validez del presupuesto',
}
_PATRON = re.compile(r'\{(\w+)\}')


def variables_de(texto):
    return set(_PATRON.findall(texto or ''))


def renderizar(texto, valores):
    """Sustituye {variable}. Devuelve (texto, variables_desconocidas, variables_sin_valor)."""
    desconocidas = sorted(v for v in variables_de(texto) if v not in VARIABLES)
    sin_valor = sorted(v for v in variables_de(texto) if v in VARIABLES and not valores.get(v))
    resultado = _PATRON.sub(lambda m: str(valores.get(m.group(1), m.group(0))), texto or '')
    return resultado, desconocidas, sin_valor


def obtener_plantilla(tipo, idioma='es', canal='EMAIL'):
    p = PlantillaMensaje.objects.filter(tipo_evento=tipo, idioma=idioma, canal=canal).first()
    return p or PlantillaMensaje.objects.filter(tipo_evento=tipo, idioma='es', canal=canal).first()


def valores_soporte():
    c = config()
    return {'soporte': c.soporte_email, 'telefono_soporte': c.soporte_telefono}


def pie_soporte(idioma='es'):
    """Todas las comunicaciones incluyen los datos de soporte (FR37)."""
    c = config()
    if idioma == 'en':
        return f'\n\n--\n{c.emisor_razon_social} · Support: {c.soporte_email} · {c.soporte_telefono} ({c.soporte_horario})'
    return f'\n\n--\n{c.emisor_razon_social} · Soporte: {c.soporte_email} · {c.soporte_telefono} ({c.soporte_horario})'
