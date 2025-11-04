from django.urls import path
from . import views

urlpatterns = [
    path('eor/', views.eor_dashboard, name='eor_dashboard'),
    path('tpc/', views.tpc_dashboard, name='tpc_dashboard'),
    path('bao/', views.bao_dashboard, name='bao_dashboard'),
]

