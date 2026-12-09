from django.urls import path

from . import views

app_name = 'facturacion'

urlpatterns = [
    path('facturas/', views.lista, name='lista'),
    path('facturas/exportar/', views.exportar, name='exportar'),
    path('facturas/nueva/', views.nueva, name='nueva'),
    path('facturas/<int:pk>/', views.detalle, name='detalle'),
    path('facturas/<int:pk>/editar/', views.nueva, name='editar'),
    path('facturas/<int:pk>/emitir/', views.emitir, name='emitir'),
    path('facturas/<int:pk>/borrar/', views.borrar, name='borrar'),
    path('facturas/<int:pk>/reenviar/', views.reenviar, name='reenviar'),
    path('facturas/<int:pk>/pdf/', views.pdf, name='pdf'),
    path('facturas/<int:pk>/rectificar/', views.rectificar, name='rectificar'),
    path('facturas/<int:pk>/anular/', views.anular, name='anular'),
    path('presupuestos/', views.presupuestos, name='presupuestos'),
    path('presupuestos/nuevo/', views.nuevo_presupuesto, name='nuevo_presupuesto'),
    path('presupuestos/<int:pk>/', views.presupuesto, name='presupuesto'),
    path('presupuestos/<int:pk>/pdf/', views.pdf_presupuesto, name='pdf_presupuesto'),
    path('aprobaciones/', views.aprobaciones, name='aprobaciones'),
    path('aprobaciones/resueltas/', views.resueltas, name='resueltas'),
    path('aprobaciones/<int:pk>/resolver/', views.resolver, name='resolver'),
    path('aprobaciones/<int:pk>/suplente/', views.suplente, name='suplente'),
]
