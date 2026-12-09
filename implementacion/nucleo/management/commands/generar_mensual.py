"""Genera las facturas recurrentes de un mes. Es idempotente: si se ejecuta dos veces no duplica nada.

    python manage.py generar_mensual              # mes actual
    python manage.py generar_mensual --mes 2026-11
"""
from datetime import date

from django.core.management import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Genera las facturas recurrentes de un mes (CU-29).'

    def add_arguments(self, parser):
        parser.add_argument('--mes', help='Mes en formato AAAA-MM')
        parser.add_argument('--sin-envio', action='store_true', help='No envía las facturas por email')

    def handle(self, *args, **opciones):
        from facturacion.generacion import generar_mensual
        from nucleo.fechas import hoy
        mes = hoy().replace(day=1)
        if opciones['mes']:
            try:
                anio, m = opciones['mes'].split('-')
                mes = date(int(anio), int(m), 1)
            except ValueError as e:
                raise CommandError('Usa el formato AAAA-MM') from e
        ej = generar_mensual(mes, enviar=not opciones['sin_envio'])
        self.stdout.write(f'{ej.get_estado_display()}: {ej.resumen}')
        if ej.detalle_errores:
            self.stdout.write(ej.detalle_errores)
