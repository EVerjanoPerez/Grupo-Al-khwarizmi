from django.urls import path

from . import views

app_name = 'usuarios'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('acceso/', views.acceso, name='login'),
    path('cargando/', views.cargando, name='cargando'),
    path('salir/', views.salir, name='salir'),
    path('recuperar/', views.recuperar, name='recuperar'),
    path('recuperar/<str:uidb64>/<str:token>/', views.nueva_contrasena, name='nueva_contrasena'),
    path('notificaciones/', views.notificaciones, name='notificaciones'),
    path('notificaciones/<int:pk>/', views.abrir_notificacion, name='abrir_notificacion'),
    path('cuenta/', views.cuenta, name='cuenta'),
    path('buscar/', views.buscar, name='buscar'),
    path('comentar/<str:tipo>/<int:pk>/', views.comentar, name='comentar'),
    path('adjuntar/<str:tipo>/<int:pk>/', views.adjuntar, name='adjuntar'),
]
