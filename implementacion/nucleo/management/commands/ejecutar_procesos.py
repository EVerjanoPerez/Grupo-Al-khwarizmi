"""Ejecuta los procesos automáticos pendientes (generación mensual, recordatorios, consulta de cobros,
tareas diarias, revisión anual y copia de seguridad). Pensado para programarlo en un cron cada hora:

    python manage.py ejecutar_procesos            # solo lo que falte hoy (idempotente)
    python manage.py ejecutar_procesos --forzar   # vuelve a ejecutarlo todo (tampoco duplica nada)
"""
from django.conf import settings
from django.core.management import BaseCommand


class Command(BaseCommand):
    help = 'Ejecuta los procesos automáticos pendientes.'

    def add_arguments(self, parser):
        parser.add_argument('--forzar', action='store_true')

    def handle(self, *args, **opciones):
        from configuracion.procesos import ejecutar_pendientes
        settings.TAREAS_SINCRONAS = True
        hechos = ejecutar_pendientes(forzar=opciones['forzar'])
        if not hechos:
            self.stdout.write('No había nada pendiente.')
        for ej in hechos:
            self.stdout.write(f'{ej.get_tipo_proceso_display()}: {ej.get_estado_display()} · {ej.resumen}')
