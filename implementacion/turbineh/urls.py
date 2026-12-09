from django.urls import include, path

urlpatterns = [
    path('', include('usuarios.urls')),
    path('clientes/', include('clientes.urls')),
    path('', include('facturacion.urls')),
    path('', include('cobros.urls')),
    path('informes/', include('informes.urls')),
    path('configuracion/', include('configuracion.urls')),
    path('', include('nucleo.urls')),
]

handler403 = 'nucleo.views.error_403'
handler404 = 'nucleo.views.error_404'
handler500 = 'nucleo.views.error_500'
