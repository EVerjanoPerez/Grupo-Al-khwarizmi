"""Ejecución de tareas largas en segundo plano (FR53.1, FR57, NFR14).

El estado de cada tarea se guarda en la base de datos (INFORME.estado, EJECUCION_PROCESO.estado),
así que no depende de la pestaña abierta. En los tests se ejecutan en el momento.
"""
import logging
import threading

from django.conf import settings
from django.db import close_old_connections, connections

log = logging.getLogger('turbineh')


def en_segundo_plano(funcion, *args, **kwargs):
    if settings.TAREAS_SINCRONAS:
        return funcion(*args, **kwargs)

    def ejecutar():
        close_old_connections()
        try:
            funcion(*args, **kwargs)
        except Exception:  # noqa: BLE001 - ningún fallo debe quedar en silencio (NFR10)
            log.exception('Fallo en la tarea en segundo plano %s', funcion.__name__)
        finally:
            connections.close_all()

    hilo = threading.Thread(target=ejecutar, name=f'tarea-{funcion.__name__}', daemon=True)
    hilo.start()
    return None
