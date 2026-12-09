import sys
from urllib.parse import quote

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse

from nucleo.fechas import hoy
from nucleo.tareas import en_segundo_plano

RUTAS_PUBLICAS = ('/acceso', '/recuperar', '/static/', '/pasarela/', '/favicon')


class AccesoObligatorioMiddleware:
    """Sin autorregistro ni páginas públicas: todo exige sesión salvo el acceso (FR1)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not request.path.startswith(RUTAS_PUBLICAS):
            destino = reverse('usuarios:login')
            if request.path != '/':
                destino += f'?next={quote(request.get_full_path())}'
            return redirect(destino)
        return self.get_response(request)


class PlanificadorMiddleware:
    """Con la primera petición del día lanza en segundo plano los procesos automáticos que falten
    (generación mensual, recordatorios, consulta de cobros, copia…). Si el servidor estuvo caído,
    al volver recupera lo pendiente sin duplicar nada (NFR10)."""

    _ultimo_dia = None

    def __init__(self, get_response):
        self.get_response = get_response
        self.activo = settings.PLANIFICADOR_AUTOMATICO and 'test' not in sys.argv

    def __call__(self, request):
        if self.activo and request.user.is_authenticated and PlanificadorMiddleware._ultimo_dia != hoy():
            PlanificadorMiddleware._ultimo_dia = hoy()
            from configuracion.procesos import ejecutar_pendientes
            en_segundo_plano(ejecutar_pendientes)
        return self.get_response(request)
