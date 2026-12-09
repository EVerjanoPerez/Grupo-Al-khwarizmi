from django.urls import path

from . import views

app_name = 'nucleo'

urlpatterns = [
    path('documentos/<str:firma>/', views.descargar, name='descargar'),
]
