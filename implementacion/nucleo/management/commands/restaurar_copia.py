"""Restaura una copia de seguridad (FR60). Para el servidor antes de ejecutarlo.

    python manage.py restaurar_copia --listar
    python manage.py restaurar_copia copia_20261209_030000.zip

Antes de sobrescribir guarda la base de datos actual junto a ella (turbineh.antes_de_restaurar_*).
"""
from django.core.management import BaseCommand, CommandError


class Command(BaseCommand):
    help = 'Restaura una copia de seguridad de la base de datos y los documentos.'

    def add_arguments(self, parser):
        parser.add_argument('fichero', nargs='?', help='Nombre del ZIP en var/copias')
        parser.add_argument('--listar', action='store_true')
        parser.add_argument('--si', action='store_true', help='No pedir confirmación')

    def handle(self, *args, **opciones):
        from configuracion.models import CopiaSeguridad
        from configuracion.procesos import carpeta_copias, restaurar_copia
        if opciones['listar'] or not opciones['fichero']:
            for f in sorted(carpeta_copias().glob('copia_*.zip'), reverse=True):
                self.stdout.write(f'{f.name}  {f.stat().st_size / 1024 / 1024:.1f} MB')
            return
        nombre = opciones['fichero']
        if not (carpeta_copias() / nombre).exists():
            raise CommandError(f'No existe {nombre} en {carpeta_copias()}')
        if not opciones['si'] and input(f'Se sustituirán los datos actuales por los de {nombre}. ¿Continuar? [s/N] ').lower() != 's':
            self.stdout.write('Cancelado.')
            return
        copia = CopiaSeguridad.objects.filter(ruta_archivo=nombre).first() or CopiaSeguridad(ruta_archivo=nombre)
        anterior = restaurar_copia(copia)
        self.stdout.write(self.style.SUCCESS(f'Copia restaurada. La base de datos anterior está en {anterior}'))
