from django.urls import path

from . import views

app_name = 'cobros'

urlpatterns = [
    path('cobros/', views.panel, name='panel'),
    path('cobros/consultar/', views.consultar, name='consultar'),
    path('cobros/registrar/', views.registrar, name='registrar'),
    path('cobros/recordatorios/', views.recordatorios, name='recordatorios'),
    path('cobros/<int:pk>/conciliar/', views.conciliar, name='conciliar'),
    path('cobros/<int:pk>/deshacer/', views.deshacer, name='deshacer'),
    path('incidencias/nueva/', views.abrir_incidencia, name='abrir_incidencia'),
    path('incidencias/<int:pk>/', views.incidencia, name='incidencia'),
    path('facturas/<int:pk>/disputa/', views.disputa, name='disputa'),
    path('pasarela/<str:proveedor>/webhook/', views.webhook, name='webhook'),
]
