from django.urls import path

from . import views

app_name = 'informes'

urlpatterns = [
    path('', views.panel, name='panel'),
    path('exportar/', views.exportar, name='exportar'),
    path('gestoria/', views.paquete, name='paquete'),
]
