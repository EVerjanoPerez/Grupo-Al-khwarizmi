from django.urls import path

from . import views

app_name = 'configuracion'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('usuarios/', views.usuarios, name='usuarios'),
    path('usuarios/invitar/', views.invitar, name='invitar'),
    path('usuarios/<int:pk>/', views.gestionar_usuario, name='gestionar_usuario'),
    path('delegaciones/', views.delegaciones, name='delegaciones'),
    path('series-impuestos-monedas/', views.facturacion, name='facturacion'),
    path('tarifas-y-umbrales/', views.tarifas, name='tarifas'),
    path('plazos-y-recordatorios/', views.plazos, name='plazos'),
    path('plantillas/', views.plantillas, name='plantillas'),
    path('cuenta-de-cobros/', views.cobros, name='cobros'),
    path('emisor/', views.emisor, name='emisor'),
    path('alertas/', views.alertas, name='alertas'),
    path('periodos/', views.periodos, name='periodos'),
    path('datos-personales/', views.datos, name='datos'),
    path('auditoria/', views.auditoria, name='auditoria'),
    path('copias-y-procesos/', views.procesos_vista, name='procesos'),
]
