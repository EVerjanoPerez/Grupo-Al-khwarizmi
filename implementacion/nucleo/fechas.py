"""Utilidades de fechas: meses en español, días laborables y prorrateos."""
import calendar
from datetime import date, timedelta

from django.utils import timezone

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre',
         'octubre', 'noviembre', 'diciembre']
MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
MESES_EN = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
            'October', 'November', 'December']


def hoy():
    return timezone.localdate()


def primer_dia(d):
    return d.replace(day=1)


def ultimo_dia(d):
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def dias_mes(d):
    return calendar.monthrange(d.year, d.month)[1]


def sumar_meses(d, n):
    m = d.month - 1 + n
    anio, mes = d.year + m // 12, m % 12 + 1
    return date(anio, mes, min(d.day, calendar.monthrange(anio, mes)[1]))


def mes_clave(d):
    """date(2026, 12, 1) -> '2026-12' (se usa en FACTURA.mes_facturado)."""
    return f'{d.year:04d}-{d.month:02d}'


def nombre_mes(d, idioma='es', anio=True):
    nombre = (MESES_EN if idioma == 'en' else MESES)[d.month - 1]
    return f'{nombre} {d.year}' if anio else nombre


def fecha_larga(d):
    return f'{d.day} de {MESES[d.month - 1]} de {d.year}'


def es_laborable(d, festivos):
    return d.weekday() < 5 and d not in festivos


def siguiente_laborable(d, festivos):
    """Regla de FR38.1: si un vencimiento o envío cae en día no laborable pasa al siguiente laborable."""
    while not es_laborable(d, festivos):
        d += timedelta(days=1)
    return d


def festivos_set():
    from configuracion.models import Festivo
    return set(Festivo.objects.values_list('fecha', flat=True))


def trimestre(d):
    return (d.month - 1) // 3 + 1


def rango_periodo(periodo, referencia=None):
    """Devuelve (inicio, fin) de la semana, mes, trimestre o año que contiene la referencia."""
    r = referencia or hoy()
    if periodo == 'semana':
        inicio = r - timedelta(days=r.weekday())
        return inicio, inicio + timedelta(days=6)
    if periodo == 'trimestre':
        mes = (trimestre(r) - 1) * 3 + 1
        inicio = date(r.year, mes, 1)
        return inicio, ultimo_dia(sumar_meses(inicio, 2))
    if periodo == 'anio':
        return date(r.year, 1, 1), date(r.year, 12, 31)
    return primer_dia(r), ultimo_dia(r)


def hace(instante):
    """Texto relativo corto: 'hace 12 min', 'hace 3 h', 'ayer', '5 dic'."""
    if instante is None:
        return '—'
    ahora = timezone.now()
    seg = (ahora - instante).total_seconds()
    if seg < 60:
        return 'ahora mismo'
    if seg < 3600:
        return f'hace {int(seg // 60)} min'
    local = timezone.localtime(instante)
    dias = (timezone.localdate() - local.date()).days
    if dias == 0:
        return f'hace {int(seg // 3600)} h'
    if dias == 1:
        return 'ayer'
    if dias < 7:
        return f'hace {dias} días'
    return f'{local.day} {MESES_CORTOS[local.month - 1]}'
