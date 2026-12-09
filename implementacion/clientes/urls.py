from django.urls import path

from . import views

app_name = 'clientes'

urlpatterns = [
    path('', views.lista, name='lista'),
    path('masivas/', views.masivas, name='masivas'),
    path('nuevo/', views.alta, name='alta'),
    path('importar/', views.importar, name='importar'),
    path('asignar/', views.asignar, name='asignar'),
    path('revision-de-rango/', views.revision, name='revision'),
    path('<int:pk>/', views.ficha, name='ficha'),
    path('<int:pk>/facturas/', views.ficha_facturas, name='facturas'),
    path('<int:pk>/contactos/', views.ficha_contactos, name='contactos'),
    path('<int:pk>/contactos/nuevo/', views.contacto, name='contacto_nuevo'),
    path('<int:pk>/contactos/<int:contacto_pk>/', views.contacto, name='contacto'),
    path('<int:pk>/actividad/', views.ficha_actividad, name='actividad'),
    path('<int:pk>/editar/', views.editar, name='editar'),
    path('<int:pk>/eliminar/', views.eliminar, name='eliminar'),
    path('<int:pk>/reactivar-ficha/', views.reactivar_cliente, name='reactivar_cliente'),
    path('<int:pk>/favorito/', views.favorito, name='favorito'),
    path('<int:pk>/pausar/', views.pausar, name='pausar'),
    path('<int:pk>/reactivar/', views.reactivar, name='reactivar'),
    path('<int:pk>/descuento/', views.descuento, name='descuento'),
    path('<int:pk>/baja/', views.baja, name='baja'),
    path('<int:pk>/facturacion-recurrente/', views.recurrente, name='recurrente'),
]
