from django.urls import path
from . import file_views as views

urlpatterns = [
    path('', views.collection),
    path('<int:file_id>/', views.detail),
    path('<int:file_id>/content/', views.content),
    path('<int:file_id>/restore/', views.restore),
    path('<int:file_id>/references/', views.reference),
]
