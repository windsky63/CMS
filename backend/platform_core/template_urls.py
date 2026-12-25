from django.urls import path
from . import template_views as views

urlpatterns=[path('',views.collection),path('<int:template_id>/',views.detail),
             path('<int:template_id>/create/',views.create)]
